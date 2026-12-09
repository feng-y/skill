import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"src"))
from chief_time.store import Store
from chief_time import group as g
from chief_time.views import ui_state
from test_group import binding


class PatrolTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.s=Store(self.tmp.name)
        self.gen=self.s.activate(binding("t1"),auto=True)["generation"]
        self.s.create_todo("a","ship","proof",["send"],auto=True)
        self.s.bind("a",binding("t2"))
        self.s.change_todo("a",1,status="blocked",next_action="external validation")
        self.s.observe("a","t2",{"status":"done","turn":1})
        w=self.claim()
        self.s.settle(w,self.gen,"material blocker")
        self.record(w,"initial","actual blocker")

    def tearDown(self):
        self.s.close();self.tmp.cleanup()

    def claim(self):
        w=self.s.prepare_wake(self.gen);self.assertIsNotNone(w);self.s.claim(w,self.gen);return w

    def record(self,w,id,body,role="chief"):
        m=next(x for x in g.members(self.s) if x["role"]==role)
        self.s.capture_group(m,[{"id":id,"kind":"native_reply","body":body,
          "created":g.now(),"source":"fixture","relation":"chief-wake:"+w}])

    def poll(self,id,quiet=True):
        self.s.timer(id,"a",0,{"reason":"external check"})
        self.s.fire_timers()
        w=self.claim()
        self.s.settle(w,self.gen,"no change" if quiet else "new finding",quiet=quiet)
        self.record(w,"native-"+id,"no change" if quiet else "new finding")
        return w

    def test_filter_before_limit_and_keep_audit(self):
        for i in range(6):self.poll("check"+str(i))
        self.assertEqual(6,g.patrol_count(self.s))
        self.assertEqual(1,len([x for x in g.timeline(self.s,2) if x["kind"]=="native_reply"]))
        self.assertIn("native:initial",[x["id"] for x in g.timeline(self.s,2)])
        self.assertNotIn("native:initial",[x["id"] for x in g.timeline(self.s,2,include_patrol=True)])
        self.assertEqual(6,len([x for x in g.timeline(self.s,100,include_patrol=True) if x["body"]=="no change"]))
        self.assertEqual(7,self.s.row("SELECT COUNT(*) n FROM group_native")["n"])
        self.assertEqual(6,ui_state(self.s)["patrol_count"])

    def test_preserve_nonquiet_uncertain_and_human_event(self):
        self.poll("material",quiet=False)
        self.s.group_input("what changed?")
        self.s.timer("mixed","a",0,{"reason":"check"})
        self.s.fire_timers()
        w=self.claim();self.s.settle(w,self.gen,"actual user response",quiet=True)
        self.record(w,"mixed-reply","actual user response")
        self.s.timer("failed","a",0,{"reason":"check"});self.s.fire_timers()
        w=self.s.prepare_wake(self.gen);self.s.delivery(w,"uncertain",{"reason":"provider error"})
        self.record(w,"api-error","API Error 429")
        ids={x["id"] for x in g.timeline(self.s,100)}
        self.assertTrue({"native:native-material","native:mixed-reply","native:api-error"}<=ids)
        self.assertEqual(0,g.patrol_count(self.s))

    def test_unchanged_quiescent_blocker_does_not_rearm(self):
        self.poll("quiet")
        self.assertTrue(self.s.waiting_after_quiet_patrol(self.s.todo("a")))
        self.assertEqual([],self.s.ensure_followups())
        # Explicit external job timer remains effective.
        self.s.timer("external","a",0,{"reason":"known external completion"})
        self.assertEqual(1,self.s.fire_timers())
        w=self.claim()
        self.s.settle(w,self.gen,"new evidence")
        self.assertFalse(self.s.waiting_after_quiet_patrol(self.s.todo("a")))
        self.assertEqual(1,len(self.s.ensure_followups()))

    def test_goal_revision_and_worker_progress_reenter(self):
        self.poll("quiet")
        self.s.change_todo("a",2,next_action="new operator evidence")
        self.assertFalse(self.s.waiting_after_quiet_patrol(self.s.todo("a")))
        w=self.claim();self.s.settle(w,self.gen,"inspect evidence")
        self.poll("quiet2")
        self.s.observe("a","t2",{"status":"working","turn":2})
        self.assertFalse(self.s.waiting_after_quiet_patrol(self.s.todo("a")))
        self.assertEqual(1,len(self.s.ensure_followups()))

    def test_active_goal_keeps_safety_poll(self):
        self.s.change_todo("a",2,status="active")
        w=self.claim();self.s.settle(w,self.gen,"active")
        self.poll("quiet")
        self.assertEqual(1,len(self.s.ensure_followups()))


if __name__=="__main__":unittest.main()
