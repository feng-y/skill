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
        self.store=Store(self.root)
        self.store.create_todo("todo-a","goal","acceptance",["send"],auto=True)
        self.store.bind("todo-a",{"address":"t1","core":"c","created_ms":1,"pid":1,"foreground_pid":1,"app":"w","session":None})
        (Path(self.root)/"engine.json").write_text(json.dumps({"engine":"superagent"}))
        self.store.engage_superagent()

    def tearDown(self):
        self.store.close();self.tmp.cleanup()

    def revision(self):
        return self.store.todo("todo-a")["revision"]

    def test_serves_only_an_absolute_superagent_profile(self):
        self.assertEqual(call({"op":"poll","root":"relative"})[0],2)
        (Path(self.root)/"engine.json").write_text(json.dumps({"engine":"native"}))
        self.assertEqual(call({"op":"brief","root":self.root,"todo":"todo-a"})[0],2)

    def test_send_authority_is_rechecked_against_the_store(self):
        request={"op":"authorize","root":self.root,"kind":"hoopoe.send","todo":"todo-a","target":"t1"}
        self.assertEqual(call(request)[1]["decision"],"allow")
        self.assertEqual(call({**request,"target":"t9"})[0],2)
        self.store.change_todo("todo-a",self.revision(),authority=[])
        self.assertEqual(call(request)[1]["decision"],"deny")

    def test_send_outcome_classes(self):
        request={"op":"send","root":self.root,"todo":"todo-a","target":"t1","operationId":"op-1","text":"go"}
        with mock.patch.object(superagent_bridge.HC,"send",side_effect=HCError("busy","status_mismatch")):
            self.assertEqual(call(request),(0,{"status":"failed","retryable":True,"error":"status_mismatch"}))
        with mock.patch.object(superagent_bridge.HC,"send",side_effect=HCError("hc returned non-JSON; outcome unconfirmed")):
            self.assertEqual(call(request)[0],3)
        with mock.patch.object(superagent_bridge.HC,"send",return_value={"started":True,"turn":4}) as sent:
            self.assertEqual(call(request)[1]["status"],"confirmed")
            self.assertTrue(sent.call_args.args[1].endswith("[superagent-op:op-1]"))

    def test_update_replays_idempotently_and_refuses_a_stale_change(self):
        rev=self.revision()
        request={"op":"update","root":self.root,"todo":"todo-a","revision":rev,"status":"active","next_action":"wait for tests"}
        self.assertEqual(call(request)[1]["status"],"confirmed")
        self.assertEqual(call(request)[1],{"status":"confirmed","receipt":{"revision":rev+1,"applied":"earlier"}})
        self.assertEqual(call({**request,"next_action":"something else"})[1]["status"],"failed")

    def test_completion_needs_explicit_evidence(self):
        request={"op":"update","root":self.root,"todo":"todo-a","revision":self.revision(),"status":"completed"}
        self.assertEqual(call(request)[1]["error"],"completion requires explicit acceptance evidence")
        self.assertEqual(self.store.todo("todo-a")["status"],"pending")

    def test_ask_dedupes_by_operation_id(self):
        request={"op":"ask","root":self.root,"todo":"todo-a","revision":self.revision(),"question":"Ship it?",
                 "basis":"tests pass","operationId":"hoopoe:todo-a:e1:0:ask"}
        first=call(request)[1]
        self.assertEqual(first["status"],"confirmed")
        self.assertEqual(call(request)[1]["receipt"]["revision"],first["receipt"]["revision"])
        self.assertEqual(self.store.row("SELECT COUNT(*) n FROM decisions")["n"],1)

    def test_check_runs_only_allowlisted_argv(self):
        request={"op":"check","root":self.root,"todo":"todo-a","target":"t1","argv":["rm","-rf","x"]}
        self.assertEqual(call(request)[1],{"status":"failed","retryable":False,"error":"check command is not on the allowlist"})
        with mock.patch.object(superagent_bridge,"cwd_of",return_value=self.tmp.name):
            reply=call({**request,"argv":["git","status","--short"]})[1]
        self.assertEqual((reply["status"],reply["receipt"]["argv"]),("confirmed",["git","status","--short"]))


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

    def test_switch_archives_the_native_binding_and_fences_its_generation(self):
        self.store.activate({"address":"t0","app":"codex","session":None},auto=False)
        old=self.store.profile()["generation"]
        p=self.engage()
        self.assertEqual((p["binding"],p["generation"]),(None,old+1))
        self.assertEqual(self.store.row("SELECT reason FROM binding_history")["reason"],"superagent engine")
        self.store.check_generation(old+1)
        from chief_time.store import Conflict
        with self.assertRaises(Conflict):
            self.store.check_generation(old)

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
