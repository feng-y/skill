import io
import json
import sys
import tempfile
from pathlib import Path
import unittest
from unittest import mock

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"src"))
from chief_time import superagent_bridge
from chief_time.bridge import HCError
from chief_time.store import Store


def call(request):
    out=io.StringIO()
    with mock.patch("sys.stdin",io.StringIO(json.dumps(request))),mock.patch("sys.stdout",out):
        code=superagent_bridge.main()
    return code,json.loads(out.getvalue())


class SuperAgentBridgeTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.root=str(Path(self.tmp.name)/"chief")
        store=Store(self.root)
        store.create_todo("todo-a","goal","acceptance",["send"],auto=True)
        store.bind("todo-a",{"address":"t1","core":"c","created_ms":1,"pid":1,"foreground_pid":1,"app":"w","session":None})

    def tearDown(self):
        self.tmp.cleanup()

    def test_refuses_production_profile_and_relative_root(self):
        with mock.patch.dict("os.environ",{"XDG_STATE_HOME":self.tmp.name}):
            self.assertEqual(call({"op":"todo","root":self.tmp.name+"/chief/default","todo":"x"})[0],2)
        self.assertEqual(call({"op":"todo","root":"relative","todo":"x"})[0],2)

    def test_revoke_denies_auto_send_but_not_a_person_approval(self):
        self.assertEqual(call({"op":"authorize","root":self.root,"todo":"todo-a","address":"t1"})[1]["decision"],"allow")
        call({"op":"revoke","root":self.root,"todo":"todo-a"})
        self.assertEqual(call({"op":"authorize","root":self.root,"todo":"todo-a","address":"t1"})[1]["decision"],"deny")
        self.assertEqual(call({"op":"authorize","root":self.root,"todo":"todo-a","address":"t1","approved":True})[1]["decision"],"allow")

    def test_send_outcome_classes(self):
        request={"op":"send","root":self.root,"todo":"todo-a","address":"t1","operationId":"op-1","text":"go"}
        with mock.patch.object(superagent_bridge.HC,"send",side_effect=HCError("busy","status_mismatch")):
            self.assertEqual(call(request),(0,{"status":"failed","retryable":True,"error":"status_mismatch"}))
        with mock.patch.object(superagent_bridge.HC,"send",side_effect=HCError("hc returned non-JSON; outcome unconfirmed")):
            self.assertEqual(call(request)[0],3)
        with mock.patch.object(superagent_bridge.HC,"send",return_value={"started":True,"turn":4}) as sent:
            self.assertEqual(call(request)[1]["status"],"confirmed")
            self.assertTrue(sent.call_args.args[1].endswith("[superagent-op:op-1]"))

    def test_status_answers_absent_only_after_the_settle_horizon(self):
        request={"op":"status","root":self.root,"todo":"todo-a","address":"t1","operationId":"op-1"}
        with mock.patch.object(superagent_bridge.HC,"screen",return_value={"text":"nothing","complete":True}):
            self.assertEqual(call({**request,"since":0})[1],{"status":"absent"})
            self.assertEqual(call({**request,"since":9e15})[1],{"status":"unknown"})
        with mock.patch.object(superagent_bridge.HC,"screen",return_value={"text":"x [superagent-op:op-1]","complete":True}):
            self.assertEqual(call({**request,"since":9e15})[1]["status"],"confirmed")


if __name__=="__main__":
    unittest.main()


class SuperAgentEngineTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.root=Path(self.tmp.name)/"chief"
        self.store=Store(self.root)
        self.store.create_todo("todo-a","goal","acceptance",["send"],auto=True)

    def tearDown(self):
        self.store.close();self.tmp.cleanup()

    def engage(self):
        (self.root/"engine.json").write_text(json.dumps({"engine":"superagent"}))
        return self.store.engage_superagent()

    def test_ack_hands_pending_rows_to_superagent_once(self):
        self.assertEqual(call({"op":"ack","root":str(self.root),"ids":[]})[0],2)
        self.assertEqual(self.engage()["mode"],"auto")
        pending=[e["id"] for e in self.store.pending_events()]
        self.assertEqual(pending,["todo:todo-a:1"])
        self.assertEqual(call({"op":"ack","root":str(self.root),"ids":pending}),(0,{"acked":1}))
        self.assertEqual(self.store.pending_events(),[])
        self.assertEqual(self.store.row("SELECT disposition FROM inbox WHERE id=?",(pending[0],))["disposition"],"superagent")

    def test_native_chief_commands_are_fenced_on_a_superagent_profile(self):
        from chief_time import cli
        from chief_time.store import Conflict
        self.engage()
        with self.assertRaisesRegex(Conflict,"SuperAgent host"):
            cli.actor(self.store,None,0)

    def unknown_native_action(self):
        self.store.db.execute("INSERT INTO actions(id,generation,todo_id,revision,kind,target,intent,state,created,updated,sender)"
                              " VALUES('a1',0,'todo-a',1,'send','t1','{}','unknown',0,0,'chief')")

    def switch(self):
        from chief_time import deployment
        with mock.patch.object(deployment,"start_driver",return_value={"state":"launched"}):
            return deployment.start_superagent(self.store,None)

    def test_refused_switch_keeps_the_native_owner(self):
        from chief_time import deployment
        from chief_time.store import Conflict
        self.unknown_native_action()
        with self.assertRaisesRegex(Conflict,"unknown native actions"):
            self.switch()
        self.assertEqual(deployment.engine(self.root),"native")
        deployment.native_only(self.store)
        self.assertEqual(self.store.profile()["mode"],"stopped")

    def test_switch_that_crashed_before_the_store_commit_converges(self):
        from chief_time import deployment
        from chief_time.store import Conflict
        (self.root/"engine.json").write_text(json.dumps({"engine":"superagent"}))
        self.unknown_native_action()
        with self.assertRaises(Conflict):
            self.switch()
        self.assertEqual(deployment.engine(self.root),"native")
        self.store.db.execute("UPDATE actions SET state='confirmed'")
        self.assertEqual(self.switch()["engine"],"superagent")
        self.assertEqual((deployment.engine(self.root),self.store.profile()["mode"]),("superagent","auto"))

    def test_refused_rerun_keeps_an_owning_superagent_engine(self):
        from chief_time import deployment
        from chief_time.store import Conflict
        self.switch()
        (self.root/"superagent").mkdir();(self.root/"superagent"/"superagent.db").write_bytes(b"")
        self.unknown_native_action()
        with self.assertRaises(Conflict):
            self.switch()
        self.assertEqual(deployment.engine(self.root),"superagent")

    def test_invalid_engine_config_fences_instead_of_falling_back_to_native(self):
        from chief_time import deployment
        from chief_time.store import Conflict
        for body in ("{","{\"engine\":\"other\"}","[]"):
            (self.root/"engine.json").write_text(body)
            with self.assertRaises(Conflict):
                deployment.native_only(self.store)
