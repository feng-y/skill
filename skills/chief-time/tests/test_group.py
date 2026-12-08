import json
import sys
import tempfile
from pathlib import Path
import unittest
from unittest.mock import patch

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"src"))
from chief_time.store import Store, Conflict
from chief_time.bridge import HCError
from chief_time import group as g


def binding(address,app="claude-code"):
    return {"address":address,"core":"fixture","created_ms":1,"pid":123,
            "foreground_pid":124,"app":app,"session":None}


class GroupTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.s=Store(self.temp.name)
        self.gen=self.s.activate(binding("t1"),auto=True)["generation"]
        self.s.create_todo("a","deliver","proof",["send"],auto=True)
        self.s.create_todo("b","other","proof",["send"],auto=True)
        self.a=binding("t2");self.s.bind("a",self.a)
        self.b=binding("t3","codex");self.s.bind("b",self.b)

    def tearDown(self):
        self.s.close();self.temp.cleanup()

    def member(self,address="t2"):
        return next(m for m in g.members(self.s) if m["address"]==address)

    def test_human_group_input_and_ambiguous_mention(self):
        with patch.dict("os.environ",{"HC_TERMINAL_ID":""}):
            r=g.say(self.s,None,"@chief","review both")
            w=self.s.prepare_wake(self.gen);events=self.s.claim(w,self.gen)
            self.assertTrue(any(e["kind"]=="human.message" and e["payload"]["message_id"]==r["message_id"] for e in events))
            self.s.bind("a",binding("t4"))
            with self.assertRaises(Conflict):g.say(self.s,None,"@a","ambiguous")
        with patch.dict("os.environ",{"HC_TERMINAL_ID":"t2"}):
            with self.assertRaises(Conflict):g.say(self.s,None,"@chief","pretend human")

    def test_busy_recipient_queues_and_fifo_drains_after_restart(self):
        class FakeHC:
            status="working"
            sent=[]
            def checked(self,b):return {"status":{"state":self.status}}
            def send(self,b,m):self.sent.append(m);self.status="working";return {"started":True}
        h=FakeHC()
        with patch.dict("os.environ",{"HC_TERMINAL_ID":""}):
            x=g.say(self.s,h,"@a","first")["action"]
            y=g.say(self.s,h,"@t2","second")["action"]
        self.assertEqual([],h.sent)
        self.assertEqual("manual",self.s.todo("a")["mode"])
        self.assertEqual("auto",self.s.todo("b")["mode"])
        self.assertEqual(0,g.deliver_queued(self.s,h))
        self.s.close();self.s=Store(self.temp.name)
        h.status="idle";self.assertEqual(1,g.deliver_queued(self.s,h))
        self.assertEqual(g.marked("first","chief-msg",x),h.sent[0])
        self.assertEqual(0,g.deliver_queued(self.s,h))
        h.status="done";self.assertEqual(1,g.deliver_queued(self.s,h))
        self.assertEqual(g.marked("second","chief-msg",y),h.sent[1])

    def test_uncertain_send_fences_later_queued_message(self):
        class FakeHC:
            def checked(self,b):return {"status":{"state":"idle"}}
            def send(self,b,m):raise HCError("timeout")
        h=FakeHC()
        with patch.dict("os.environ",{"HC_TERMINAL_ID":""}):
            x=g.say(self.s,h,"@a","first")["action"]
            y=g.say(self.s,h,"@a","second")["action"]
        g.deliver_queued(self.s,h);g.deliver_queued(self.s,h)
        self.assertEqual("unknown",self.s.row("SELECT state FROM actions WHERE id=?",(x,))["state"])
        self.assertEqual("prepared",self.s.row("SELECT state FROM actions WHERE id=?",(y,))["state"])
        self.s.set_mode("stopped")
        self.assertFalse(self.s.admit_human_send(y))
        self.assertEqual("prepared",self.s.row("SELECT state FROM actions WHERE id=?",(y,))["state"])

    def test_exact_native_marker_and_reply_reconciliation(self):
        aid=self.s.queue_human_send("a",self.a,1,"do actual work")
        self.assertTrue(self.s.admit_human_send(aid))
        m=self.member()
        marker="chief-msg:"+aid
        full=g.marked("do actual work","chief-msg",aid)
        self.assertEqual(marker,g.correlated_input(self.s,m,'<hc from="t1">'+full+"</hc>",{marker}))
        self.assertIsNone(g.correlated_input(self.s,m,g.marked("different text","chief-msg",aid),{marker}))
        r={"id":"native-record","kind":"native_reply","body":"<actual response>","created":g.now(),
           "session_id":"session","source":"claude native transcript / fixture","relation":marker}
        self.assertEqual(1,self.s.capture_group(m,[r]))
        self.assertEqual(0,self.s.capture_group(m,[r]))
        self.assertEqual("confirmed",self.s.row("SELECT state FROM actions WHERE id=?",(aid,))["state"])
        self.assertEqual(1,len(self.s.rows("SELECT id FROM inbox WHERE kind='worker.reply'")))
        thread=g.timeline(self.s,thread=aid)
        self.assertEqual(["dispatch","native_reply"],[x["kind"] for x in thread])
        self.assertEqual("replied",thread[0]["state"])
        self.assertEqual("<actual response>",thread[1]["body"])
        self.assertEqual("t2",thread[1]["speaker"])

    def test_released_member_cannot_append_late_reply(self):
        m=self.member()
        self.s.unbind("a","t2")
        r={"id":"late","kind":"native_reply","body":"late","created":g.now(),"source":"fixture"}
        self.assertEqual(0,self.s.capture_group(m,[r]))

    def test_native_parsers_filter_tools_and_reasoning(self):
        common={"timestamp":"2026-01-01T00:00:00Z","sessionId":"s","uuid":"u","type":"assistant"}
        msg={"role":"assistant","stop_reason":"end_turn","content":[{"type":"thinking","thinking":"not visible"},{"type":"text","text":"real"}]}
        self.assertEqual("real",g.parse_record({**common,"message":msg},"claude")["body"])
        self.assertIsNone(g.parse_record({**common,"isSidechain":True,"message":msg},"claude"))
        self.assertIsNone(g.parse_record({**common,"message":{**msg,"stop_reason":"tool_use"}},"claude"))
        self.assertIsNone(g.parse_record({**common,"type":"api-request-blob","message":msg},"claude"))
        codex={"timestamp":common["timestamp"],"type":"event_msg","payload":{"type":"task_complete","turn_id":"r","last_agent_message":"native result"}}
        self.assertEqual("native result",g.parse_record(codex,"codex")["body"])
        self.assertIsNone(g.parse_record({**codex,"payload":{"type":"reasoning","turn_id":"r"}},"codex"))

    def test_incomplete_json_line_is_not_consumed(self):
        path=Path(self.temp.name)/"fixture.jsonl"
        rec={"timestamp":"2026-01-01T00:00:00Z","sessionId":"s","uuid":"u","type":"assistant",
             "message":{"role":"assistant","stop_reason":"end_turn","content":[{"type":"text","text":"real"}]}}
        path.write_text(json.dumps(rec))
        records,cursor=g.tail_records(path,"claude",0)
        self.assertEqual(([],0),(records,cursor))
        with path.open("a") as f:f.write("\n")
        records,cursor=g.tail_records(path,"claude",cursor)
        self.assertEqual(1,len(records));self.assertEqual(path.stat().st_size,cursor)

if __name__=="__main__":
    unittest.main()
