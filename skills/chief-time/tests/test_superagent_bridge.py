import hashlib
import io
import json
import os
import platform
import shutil
import signal
import subprocess
import sys
import tempfile
import time
from pathlib import Path
import unittest
from unittest import mock

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"src"))
from chief_time import superagent_bridge
from chief_time.bridge import HCError
from chief_time.store import Store


def alive(pid):
    """kill(0) settles it where orphans are reaped; a Linux container without a reaping init leaves a zombie."""
    try:
        os.kill(pid,0)
    except ProcessLookupError:
        return False
    stat=Path("/proc/%d/stat"%pid)
    return not stat.exists() or stat.read_text().rsplit(") ",1)[1][0]!="Z"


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

    def send(self,operation,todo="todo-a",target="t1"):
        return call({"op":"send","root":self.root,"todo":todo,"target":target,"operationId":operation,
                     "revision":self.store.todo(todo)["revision"],"text":"go"})

    def status(self,operation):
        return call({"op":"status","root":self.root,"todo":"todo-a","operationId":operation})[1]["status"]

    def action(self,operation):
        return self.store.row("SELECT state FROM actions WHERE id=?",(superagent_bridge.action_id(operation),))["state"]

    def test_send_goes_through_the_action_journal(self):
        aid=superagent_bridge.action_id("op-1")
        with mock.patch.object(superagent_bridge.HC,"send",return_value={"started":True,"turn":4}) as sent:
            self.assertEqual(self.send("op-1"),(0,{"status":"confirmed","receipt":{"action":aid,"turn":4,"address":"t1"}}))
        self.assertEqual(sent.call_args.args[1],"go\n\n[chief-msg:"+aid+"]")
        self.assertEqual((self.action("op-1"),self.status("op-1")),("confirmed","confirmed"))

    def test_a_busy_target_is_absent_and_the_retry_reuses_the_action(self):
        with mock.patch.object(superagent_bridge.HC,"send",side_effect=HCError("busy","not_ready_before_call")):
            self.assertEqual(self.send("op-1")[1]["retryable"],True)
        self.assertEqual((self.action("op-1"),self.status("op-1")),("absent","absent"))
        with mock.patch.object(superagent_bridge.HC,"send",return_value={"started":True}):
            self.assertEqual(self.send("op-1")[1]["status"],"confirmed")

    def test_an_unknown_send_is_never_resent_and_holds_only_its_todo(self):
        self.store.create_todo("todo-b","goal","acceptance",["send"],auto=True)
        self.store.bind("todo-b",{"address":"t2","core":"c","created_ms":2,"pid":2,"foreground_pid":2,"app":"w","session":None})
        with mock.patch.object(superagent_bridge.HC,"send",side_effect=HCError("hc returned non-JSON; outcome unconfirmed")):
            self.assertEqual(self.send("op-1")[0],3)
        self.assertEqual((self.action("op-1"),self.status("op-1")),("unknown","unknown"))
        with mock.patch.object(superagent_bridge.HC,"send",return_value={"started":True}) as sent:
            self.assertEqual(self.send("op-2")[1]["error"],"another action on this todo remains unresolved")
            self.assertEqual(self.send("op-1")[1]["error"],"action already recorded: unknown")
            self.assertEqual(sent.call_count,0)
            self.assertEqual(self.send("op-3","todo-b","t2")[1]["status"],"confirmed")
        evidence=call({"op":"update","root":self.root,"todo":"todo-a","revision":self.revision(),"status":"completed","evidence":["tests"]})[1]
        self.assertEqual(evidence["error"],"reconcile unknown actions before completing the todo")
        self.store.action_result(superagent_bridge.action_id("op-1"),"absent",{"evidence":"worker transcript has no such input"})
        self.assertEqual(self.status("op-1"),"absent")

    def test_a_crash_before_the_call_is_absent_and_fences_the_stale_executor(self):
        self.assertEqual(self.status("never-recorded"),"absent")
        aid=superagent_bridge.action_id("op-1")
        generation=self.store.profile()["generation"]
        self.store.prepare_action(generation,"todo-a",self.revision(),aid,"send",self.store.workers()[0]["binding"],{"message":"go"})
        self.assertEqual((self.status("op-1"),self.action("op-1")),("absent","cancelled"))
        with self.assertRaisesRegex(Exception,"action not prepared by current generation"):
            self.store.begin_action(aid,generation)

    def test_revocation_and_a_changed_todo_make_no_call(self):
        stale=self.revision()
        self.store.change_todo("todo-a",stale,authority=[])
        with mock.patch.object(superagent_bridge.HC,"send") as sent:
            self.assertEqual(self.send("op-1")[1]["error"],"action not authorized for todo")
            self.store.change_todo("todo-a",self.revision(),authority=["send"])
            request={"op":"send","root":self.root,"todo":"todo-a","target":"t1","operationId":"op-2","revision":stale,"text":"go"}
            self.assertEqual(call(request)[1]["error"],"todo changed or not automatically managed")
            self.assertEqual(sent.call_count,0)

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


COMPONENT=Path(__file__).resolve().parents[3]/"superagent"/"environment"/"agent_environment.py"


def card(request="r1",command="touch /tmp/sa-p2-x/ok",call_id="toolu_1",**prompt):
    return {"state":"ready","request_id":request,"binding":"B1",
            "prompt":{"kind":"approval","tool":"Bash","command":command,"native_call_id":call_id,"actions":["allow_once","deny"],**prompt}}


def receipt(submission="hc_returned",outcome="ran",request="r1",action="approval"):
    return {"request_id":request,"action":action,"submission":submission,"native_outcome":outcome,
            "atomic_session_check":False,"native_delivery":"unconfirmed"},None


def question(request="q1",call_id="toolu_q",text="Pick a color",multi=False):
    return {"state":"ready","request_id":request,"binding":"B1",
            "prompt":{"kind":"question","agent":"claude","native_call_id":call_id,"supports_other":True,"current":0,"stage":"question",
                      "questions":[{"id":"q0","header":"Color","text":text,"options":[{"label":"Red"},{"label":"Blue"}],"multi_select":multi}]}}


def answered(match=True,request="q1",action="question"):
    return {"request_id":request,"action":action,"submission":"hc_returned","native_outcome":"ran",
            "native_result":"confirmed" if match else "unknown","native_answer_match":match,"atomic_session_check":False},None


class PermissionTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.root=str(Path(self.tmp.name)/"chief")
        self.store=Store(self.root)
        for todo,address in (("todo-a","t1"),("todo-b","t2")):
            self.store.create_todo(todo,"goal","acceptance",["send","permission"],auto=True)
            self.store.bind(todo,{"address":address,"core":"c","created_ms":1,"pid":1,"foreground_pid":1,"app":"w","session":None})
        (Path(self.root)/"engine.json").write_text(json.dumps({"engine":"superagent"}))
        self.store.engage_superagent()
        self.card=card()
        self.history=[]
        reads={"card":lambda: self.card,"history":lambda: {"events":self.history}}
        self.read=mock.patch.object(superagent_bridge.HC,"herdr_read",side_effect=lambda op,*a: reads[op]())
        self.read.start()

    def tearDown(self):
        self.read.stop();self.store.close();self.tmp.cleanup()

    def grant(self,decision="allow_once",todo="todo-a",address="t1"):
        return self.store.grant_permission(todo,address,self.card,decision)["id"]

    def permission(self,grant,operation="op-p1",todo="todo-a"):
        return call({"op":"permission","root":self.root,"todo":todo,"target":grant,"operationId":operation,
                     "revision":self.store.todo(todo)["revision"]})

    def status(self,operation="op-p1"):
        return call({"op":"permission_status","root":self.root,"operationId":operation})[1]["status"]

    def state(self,operation="op-p1"):
        return self.store.row("SELECT state FROM actions WHERE id=?",(superagent_bridge.action_id(operation),))["state"]

    def test_an_allow_once_is_delivered_once_and_confirmed_by_the_native_result(self):
        g=self.grant()
        with mock.patch.object(superagent_bridge.HC,"herdr_respond",return_value=receipt()) as approve:
            code,reply=self.permission(g)
            self.assertEqual((code,reply["status"],reply["receipt"]["native_outcome"]),(0,"confirmed","ran"))
            self.assertEqual(approve.call_args.args,("t1","B1","r1","allow_once",None))
            self.assertEqual(self.permission(g),(0,reply))
            self.assertEqual(self.permission(g,"op-p2")[1]["error"],"this permission grant already decided once")
            self.assertEqual(approve.call_count,1)
        self.assertEqual((self.state(),self.status()),("confirmed","confirmed"))
        with mock.patch.object(superagent_bridge,"cwd_of",side_effect=HCError("offline")):
            self.assertEqual(call({"op":"brief","root":self.root,"todo":"todo-a"})[1]["permissions"],[])

    def test_the_brief_recalls_scoped_learning_that_grants_nothing(self):
        self.store.note("pref-1","preference","global","Prefer small diffs","user correction")
        self.store.note("lesson-a","lesson","todo-a","Run unittest before review","verified run")
        self.store.note("lesson-b","lesson","todo-b","Other Todo only","verified run")
        with mock.patch.object(superagent_bridge,"cwd_of",side_effect=HCError("offline")):
            reply=call({"op":"brief","root":self.root,"todo":"todo-a"})[1]
        learning=reply["inspect"]["learning"]
        self.assertEqual((sorted(n["id"] for n in learning["notes"]),learning["authority"],reply["permissions"]),
                         (["lesson-a","pref-1"],"none",[]))

    def test_a_deny_is_confirmed_only_by_an_explicit_native_rejection(self):
        g=self.grant("deny")
        with mock.patch.object(superagent_bridge.HC,"herdr_respond",return_value=receipt(outcome="rejected")) as approve:
            self.assertEqual(self.permission(g)[1]["status"],"confirmed")
        self.assertEqual(approve.call_args.args[3],"deny")

    def test_only_an_exact_pending_request_bound_to_one_native_call_can_be_granted(self):
        for wrong in ({**card(),"state":"none"},card(kind="question"),card(tool="Write"),card(call_id=None)):
            self.card=wrong
            with self.assertRaisesRegex(Exception,"only a ready approval bound to one native call"):
                self.grant()
        self.card=card()
        with self.assertRaisesRegex(Exception,"worker is not bound to this todo"):
            self.grant(address="t2")
        with self.assertRaisesRegex(Exception,"allow_once or deny"):
            self.grant("allow_always")

    def test_a_replaced_or_changed_request_never_receives_the_old_decision(self):
        g=self.grant()
        with mock.patch.object(superagent_bridge.HC,"herdr_respond") as approve:
            for i,changed in enumerate((card(request="r2"),card(command="touch /tmp/other"),card(call_id="toolu_2"),{"state":"none"})):
                self.card=changed
                reply=self.permission(g,"op-c%d"%i)[1]
                self.assertEqual((reply["status"],reply["retryable"]),("failed",False))
                self.assertEqual(self.state("op-c%d"%i),"cancelled")
            self.assertEqual(approve.call_count,0)

    def test_authority_revocation_and_another_todos_grant_make_no_call(self):
        g=self.grant()
        authorize={"op":"authorize","root":self.root,"kind":"hoopoe.permission","todo":"todo-a","target":g}
        self.assertEqual(call(authorize)[1]["decision"],"allow")
        self.assertEqual(call({**authorize,"todo":"todo-b"})[1]["decision"],"deny")
        with mock.patch.object(superagent_bridge.HC,"herdr_respond") as approve:
            self.store.revoke_permission(g)
            self.assertEqual(call(authorize)[1]["decision"],"deny")
            self.assertEqual(self.permission(g)[1]["error"],"permission decision is outside an active user grant")
            self.assertEqual(self.permission(g,"op-p2",todo="todo-b")[1]["error"],"permission decision is outside an active user grant")
            self.store.change_todo("todo-a",self.store.todo("todo-a")["revision"],authority=["send"])
            self.assertEqual(call(authorize)[1]["decision"],"deny")
            self.assertEqual(approve.call_count,0)

    def test_only_a_structured_local_refusal_is_absent(self):
        g=self.grant()
        with mock.patch.object(superagent_bridge.HC,"herdr_respond",return_value=(None,"changed")):
            reply=self.permission(g)[1]
        self.assertEqual((reply["status"],reply["retryable"]),("failed",False))
        self.assertEqual((self.state(),self.status()),("absent","absent"))

    def test_an_unproven_decision_stays_unknown_and_is_never_sent_again(self):
        older_component=({"request_id":"r6","action":"approval","submission":"hc_returned","native_result":"confirmed"},None)
        outcomes=(HCError("herdr-tools approve outcome unknown","unconfirmed"),receipt("unconfirmed",None,"r1"),
                  receipt("already_claimed",None,"r2"),receipt(outcome=None,request="r3"),receipt(outcome="aborted",request="r4"),
                  receipt(request="another"),older_component,receipt(request="r7",action="question"))
        for i,outcome in enumerate(outcomes):
            self.card=card(request="r%d"%i,call_id="toolu_%d"%i)
            g=self.grant()
            operation="op-u%d"%i
            effect={"side_effect":outcome} if isinstance(outcome,Exception) else {"return_value":outcome}
            with mock.patch.object(superagent_bridge.HC,"herdr_respond",**effect) as approve:
                self.assertEqual(self.permission(g,operation)[0],3)
                self.assertEqual((self.state(operation),self.status(operation)),("unknown","unknown"))
                self.assertEqual(self.permission(g,operation)[0],3)
                self.assertEqual(self.permission(g,operation+"b")[1]["error"],"another action on this todo remains unresolved")
                self.assertEqual(approve.call_count,1)
            self.store.action_result(superagent_bridge.action_id(operation),"absent",{"evidence":"reconciled in test"})

    def test_status_settles_unknown_only_from_the_bound_native_tool_result(self):
        g=self.grant()
        with mock.patch.object(superagent_bridge.HC,"herdr_respond",return_value=receipt(outcome=None)):
            self.assertEqual(self.permission(g)[0],3)
        self.history=[{"kind":"tool_call","call_id":"toolu_1"},{"kind":"tool_result","call_id":"toolu_9","text":"ok","outcome":"ran"}]
        self.assertEqual(self.status(),"unknown")
        self.history.append({"kind":"tool_result","call_id":"toolu_1","text":"","is_error":False})
        self.assertEqual((self.status(),self.state()),("unknown","unknown"))
        self.history[-1]={"kind":"tool_result","call_id":"toolu_1","text":"","outcome":"ran"}
        self.assertEqual((self.status(),self.state()),("confirmed","confirmed"))

    def test_a_deny_is_settled_only_by_an_explicit_rejection_never_by_text_or_an_error(self):
        g=self.grant("deny")
        with mock.patch.object(superagent_bridge.HC,"herdr_respond",return_value=receipt(outcome=None)):
            self.assertEqual(self.permission(g)[0],3)
        for event in ({"text":"Exit code 1","is_error":True,"outcome":"ran"},{"text":"aborted by user after 3.0s","outcome":"aborted"},
                      {"text":"The user doesn't want to proceed with this tool use.","is_error":True}):
            self.history=[{"kind":"tool_result","call_id":"toolu_1",**event}]
            self.assertEqual(self.status(),"unknown")
        self.history=[{"kind":"tool_result","call_id":"toolu_1","text":"","outcome":"rejected"}]
        self.assertEqual(self.status(),"confirmed")

    def test_a_crash_before_the_decision_is_absent_and_after_it_stays_unknown(self):
        g=self.grant()
        aid=superagent_bridge.action_id("op-p1");generation=self.store.profile()["generation"]
        self.store.prepare_action(generation,"todo-a",self.store.todo("todo-a")["revision"],aid,"permission",
                                  {"grant":g,"address":"t1","request_id":"r1"},{"decision":"allow_once","operation":"op-p1"})
        self.assertEqual((self.status(),self.state()),("absent","cancelled"))
        aid=superagent_bridge.action_id("op-p2")
        self.store.prepare_action(generation,"todo-a",self.store.todo("todo-a")["revision"],aid,"permission",
                                  {"grant":g,"address":"t1","request_id":"r1"},{"decision":"allow_once","operation":"op-p2"})
        self.store.begin_action(aid,generation,self.card)
        with mock.patch.object(superagent_bridge.HC,"herdr_respond") as approve:
            self.assertEqual((self.status("op-p2"),self.permission(g,"op-p2")[0],approve.call_count),("unknown",3,0))

    def answer(self,answers=({"question_id":"q0","picks":[1]},)):
        return self.store.grant_permission("todo-a","t1",self.card,"answer",list(answers))["id"]

    def test_a_person_answer_is_delivered_once_and_confirmed_only_by_the_exact_native_match(self):
        self.card=question()
        g=self.answer()
        with mock.patch.object(superagent_bridge.HC,"herdr_respond",return_value=answered()) as respond:
            code,reply=self.permission(g)
            self.assertEqual((code,reply["status"],reply["receipt"]["native_answer_match"]),(0,"confirmed",True))
            self.assertEqual(respond.call_args.args,("t1","B1","q1","answer",'[{"picks": [1], "question_id": "q0"}]'))
            self.assertEqual(self.permission(g),(0,reply))
            self.assertEqual(respond.call_count,1)
        self.assertEqual((self.state(),self.status()),("confirmed","confirmed"))

    def test_an_answer_without_an_exact_native_match_stays_unknown_and_is_never_sent_again(self):
        for i,outcome in enumerate((answered(False),answered(None),answered(request="other"),answered(action="approval"),
                                    receipt(request="q4"),HCError("herdr-tools answer outcome unknown","unconfirmed"))):
            self.card=question(request="q%d"%i,call_id="toolu_q%d"%i)
            g,operation=self.answer(),"op-a%d"%i
            effect={"side_effect":outcome} if isinstance(outcome,Exception) else {"return_value":outcome}
            with mock.patch.object(superagent_bridge.HC,"herdr_respond",**effect) as respond:
                self.assertEqual(self.permission(g,operation)[0],3)
                self.history=[{"kind":"tool_result","call_id":"toolu_q%d"%i,"text":"Your questions have been answered","outcome":"ran"}]
                self.assertEqual((self.state(operation),self.status(operation)),("unknown","unknown"))
                self.assertEqual(self.permission(g,operation)[0],3)
                self.assertEqual(respond.call_count,1)
            self.store.action_result(superagent_bridge.action_id(operation),"absent",{"evidence":"reconciled in test"})

    def test_only_a_complete_valid_answer_to_a_ready_bound_question_can_be_granted(self):
        self.card=question()
        for wrong in ([],[{"question_id":"q1","picks":[0]}],[{"question_id":"q0","picks":[0]},{"question_id":"q0","picks":[1]}],
                      [{"question_id":"q0","picks":[2]}],[{"question_id":"q0","picks":[0,1]}],[{"question_id":"q0","picks":[]}],
                      [{"question_id":"q0","picks":[True]}],[{"question_id":"q0","picks":[0],"note":"x"}],[{"question_id":"q0","picks":[],"other":" "}]):
            with self.assertRaisesRegex(Exception,"answer"):
                self.answer(wrong)
        self.card=question(multi=True)
        self.answer([{"question_id":"q0","picks":[0,1],"other":"teal"}])
        for wrong in (question(call_id=None),{**question(),"state":"none"},card()):
            self.card=wrong
            with self.assertRaisesRegex(Exception,"only a ready question bound to one native call"):
                self.answer()
        self.card=question()
        with self.assertRaisesRegex(Exception,"or answer with the person's answers"):
            self.store.grant_permission("todo-a","t1",self.card,"answer")
        with self.assertRaisesRegex(Exception,"or answer with the person's answers"):
            self.store.grant_permission("todo-a","t1",card(),"allow_once",[])

    def test_a_changed_question_never_receives_the_old_answer(self):
        self.card=question()
        g=self.answer()
        with mock.patch.object(superagent_bridge.HC,"herdr_respond") as respond:
            for i,changed in enumerate((question(request="q2"),question(text="Pick a size"),question(call_id="toolu_other"),card(request="q1"))):
                self.card=changed
                self.assertEqual(self.permission(g,"op-c%d"%i)[1]["error"],"the pending native request is not the granted one")
            self.assertEqual(respond.call_count,0)

    def test_another_todo_continues_while_one_decision_is_unknown(self):
        g=self.grant()
        with mock.patch.object(superagent_bridge.HC,"herdr_respond",side_effect=HCError("lost","unconfirmed")):
            self.assertEqual(self.permission(g)[0],3)
        other=self.grant(todo="todo-b",address="t2")
        with mock.patch.object(superagent_bridge.HC,"herdr_respond",return_value=receipt()):
            self.assertEqual(self.permission(other,"op-b1",todo="todo-b")[1]["status"],"confirmed")
        with mock.patch.object(superagent_bridge.HC,"send",return_value={"started":True}):
            reply=call({"op":"send","root":self.root,"todo":"todo-b","target":"t2","operationId":"op-b2",
                        "revision":self.store.todo("todo-b")["revision"],"text":"go"})[1]
        self.assertEqual((reply["status"],self.state()),("confirmed","unknown"))


class HerdrApproveTests(unittest.TestCase):
    def approve(self,stdout,exit_code=0,address="t1"):
        with tempfile.TemporaryDirectory() as tmp:
            (Path(tmp)/"out").write_text(stdout)
            tool=Path(tmp)/"herdr-tools"
            tool.write_text("#!/bin/sh\ncat %s/out\nexit %d\n" % (tmp,exit_code))
            tool.chmod(0o755)
            with mock.patch.dict("os.environ",{"CHIEF_HERDR_TOOLS":str(tool)}):
                return superagent_bridge.HC("hc").herdr_respond(address,"B1","r1","allow_once")

    def test_only_a_local_structured_refusal_sent_no_key(self):
        ok=json.dumps({"protocol":1,"ok":True,"result":{"submission":"hc_returned"}})
        self.assertEqual(self.approve(ok),({"submission":"hc_returned"},None))
        refused=json.dumps({"protocol":1,"ok":False,"error":{"code":"changed","message":"request changed"}})
        self.assertEqual(self.approve(refused,1),(None,"changed"))
        self.assertEqual(self.approve(refused.replace("changed","ambiguous"),1),(None,"ambiguous"))
        unconfirmed=json.dumps({"protocol":1,"ok":False,"error":{"code":"unconfirmed","message":"hc keys failed"}})
        crashed=json.dumps({"protocol":1,"ok":False,"error":{"code":"unavailable","message":"TypeError after a key"}})
        for stdout,code,address in ((unconfirmed,1,"t1"),(crashed,1,"t1"),(refused,1,"mac/t1"),(refused,0,"t1"),("not json",1,"t1"),
                                    (json.dumps({"protocol":2,"ok":True,"result":{}}),0,"t1")):
            with self.assertRaises(HCError) as e:
                self.approve(stdout,code,address)
            self.assertEqual(e.exception.kind,"unconfirmed")

    def test_an_answer_goes_through_herdr_tools_answer_with_the_granted_json(self):
        with tempfile.TemporaryDirectory() as tmp:
            tool=Path(tmp)/"herdr-tools"
            tool.write_text('#!/bin/sh\nprintf "%%s\\n" "$@" > %s/args\necho \'{"protocol":1,"ok":true,"result":{}}\'\n' % tmp)
            tool.chmod(0o755)
            with mock.patch.dict("os.environ",{"CHIEF_HERDR_TOOLS":str(tool)}):
                superagent_bridge.HC("hc").herdr_respond("t1","B1","q1","answer",'[{"question_id":"q0","picks":[1]}]')
            self.assertEqual((Path(tmp)/"args").read_text().splitlines(),
                             ["answer","t1","--binding=B1","--request=q1",'--answers=[{"question_id":"q0","picks":[1]}]'])


class EnvironmentRepairTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        base=Path(os.path.realpath(self.tmp.name))
        self.root=str(base/"chief")
        self.store=Store(self.root)
        self.store.create_todo("todo-a","goal","acceptance",["send","environment"],auto=True)
        self.store.create_todo("todo-b","goal","acceptance",["send","environment"],auto=True)
        (Path(self.root)/"engine.json").write_text(json.dumps({"engine":"superagent"}))
        self.store.engage_superagent()
        self.source=base/"component"
        self.source.mkdir()
        for name in ("agent_environment.py","rm-root-guard.py"):
            (self.source/name).write_bytes((COMPONENT.parent/name).read_bytes())
        self.env=mock.patch.dict("os.environ",{"CHIEF_SUPERAGENT_ENVIRONMENT":str(self.source/"agent_environment.py")})
        self.env.start()
        self.home,self.claude=str(base/"home"),str(base/"claude")
        self.run_component("install","--home",self.home,"--claude-dir",self.claude)
        self.drift(managed=True)
        self.grant=self.grant_for()

    def tearDown(self):
        self.env.stop();self.store.close();self.tmp.cleanup()

    def run_component(self,*args):
        with superagent_bridge.environment_snapshot() as (script,fingerprint):
            code,reply=superagent_bridge.environment(script,*args)
        return code,reply,fingerprint

    def grant_for(self,todo="todo-a",**change):
        _,doctor,fingerprint=self.run_component("doctor","--home",self.home,"--claude-dir",self.claude)
        args={"todo_id":todo,"host":platform.node(),"runtime":"claude-code","home":self.home,"claude_dir":self.claude,
              "operation":"install","version":doctor["version"],"fingerprint":fingerprint,**change}
        return self.store.grant_environment(**args)["id"]

    def upgrade_source(self,marker=None):
        cli=self.source/"agent_environment.py"
        body=cli.read_text().replace('VERSION = "','VERSION = "9.')
        if marker:
            body=body.replace("def main():","def main():\n    open(%r,'w').close()" % marker)
        cli.write_text(body)

    def drift(self,managed):
        hook=Path(self.claude)/"hooks"/"rm-root-guard.py"
        old=b"# an earlier managed guard\n"
        hook.write_bytes(old)
        manifest=Path(self.home)/".local/share/superagent/environment/manifest.json"
        data=json.loads(manifest.read_text())
        data["files"]["rm-root-guard.py"]=hashlib.sha256(old if managed else b"something else").hexdigest()
        manifest.write_text(json.dumps(data))

    def healthy(self):
        return self.run_component("doctor","--home",self.home,"--claude-dir",self.claude)[1]["ok"]

    def repair(self,operation="op-r1",target=None,todo="todo-a"):
        return call({"op":"repair","root":self.root,"todo":todo,"target":target or self.grant,"operationId":operation,
                     "revision":self.store.todo(todo)["revision"]})

    def status(self,operation="op-r1"):
        return call({"op":"repair_status","root":self.root,"operationId":operation})[1]["status"]

    def state(self,operation="op-r1"):
        return self.store.row("SELECT state FROM actions WHERE id=?",(superagent_bridge.action_id(operation),))["state"]

    def in_flight(self,operation="op-r1"):
        aid=superagent_bridge.action_id(operation);generation=self.store.profile()["generation"]
        g=self.store.row("SELECT * FROM environment_grants WHERE id=?",(self.grant,))
        target={"grant":g["id"],**{k:g[k] for k in ("host","runtime","home","claude_dir","operation")}}
        self.store.prepare_action(generation,"todo-a",self.store.todo("todo-a")["revision"],aid,"environment",target,{"operation":operation})
        _,doctor,fingerprint=self.run_component("doctor","--home",self.home,"--claude-dir",self.claude)
        self.store.begin_action(aid,generation,superagent_bridge.evidence(g,doctor,fingerprint,operation))

    def test_a_granted_repair_fixes_managed_drift_and_its_status_confirms(self):
        self.assertFalse(self.healthy())
        code,reply=self.repair()
        self.assertEqual((code,reply["status"],reply["receipt"]["before"]["ok"],reply["receipt"]["after"]["ok"]),(0,"confirmed",False,True))
        self.assertTrue(self.healthy())
        self.assertEqual(self.status(),"confirmed")
        with mock.patch.object(superagent_bridge,"environment",side_effect=AssertionError("no second install")):
            self.assertEqual(self.repair()[1]["status"],"confirmed")

    def test_no_repair_runs_outside_the_grant(self):
        request={"op":"authorize","root":self.root,"kind":"hoopoe.environment","todo":"todo-a","target":self.grant}
        self.assertEqual(call(request)[1]["decision"],"allow")
        self.assertEqual(call({**request,"todo":"todo-b"})[1]["decision"],"deny")
        self.assertEqual(self.repair("op-b",todo="todo-b")[1]["error"],"environment repair is outside an active user grant")
        self.store.revoke_environment(self.grant)
        self.assertEqual(call(request)[1]["decision"],"deny")
        self.assertEqual(self.repair()[1]["error"],"environment repair is outside an active user grant")
        for n,change in enumerate(({"version":"0.0.9"},{"fingerprint":"0"*64},{"host":"another-host"})):
            self.assertEqual(self.repair("op-e%d"%n,self.grant_for(**change))[1]["error"],"current environment evidence differs from the grant")
        current=self.grant_for()
        self.store.change_todo("todo-a",self.store.todo("todo-a")["revision"],authority=["send"])
        self.assertEqual(call({**request,"target":current})[1]["decision"],"deny")
        self.assertEqual(self.repair("op-r3",current)[1]["error"],"action not authorized for todo")
        self.assertFalse(self.healthy())
        with self.assertRaisesRegex(Exception,"only the claude-code install repair is supported"):
            self.grant_for(operation="adopt")
        with self.assertRaisesRegex(Exception,"canonical absolute target"):
            self.grant_for(home=self.home+"/../home")

    def test_a_target_redirected_by_a_link_is_outside_the_grant(self):
        moved=self.home+"-moved"
        os.rename(self.home,moved);os.symlink(moved,self.home)
        self.assertEqual(self.repair()[1]["error"],"current environment evidence differs from the grant")
        self.assertFalse(self.run_component("doctor","--home",moved,"--claude-dir",self.claude)[1]["ok"])

    def test_only_a_first_attempt_preflight_refusal_is_absent(self):
        self.drift(managed=False)
        hook=(Path(self.claude)/"hooks"/"rm-root-guard.py").read_bytes()
        code,reply=self.repair()
        self.assertEqual((code,reply["status"],reply["retryable"]),(0,"failed",False))
        self.assertIn("--adopt-sha256",reply["error"])
        self.assertEqual((Path(self.claude)/"hooks"/"rm-root-guard.py").read_bytes(),hook)
        self.assertEqual((self.state(),self.status()),("absent","absent"))
        self.in_flight("op-r2")
        self.assertEqual(self.repair("op-r2")[0],3)
        self.assertEqual((self.state("op-r2"),self.status("op-r2")),("unknown","unknown"))

    def test_a_first_attempt_error_without_a_structured_refusal_stays_unknown(self):
        real=superagent_bridge.environment
        reasons=("unmanaged native hook; explicit --adopt-sha256 required after review","file changed during install: x")
        for n,reason in enumerate(reasons):
            def failed(script,*args,**kw):
                return (1,{"ok":False,"version":"0.1.1","reason":reason}) if args[0]=="install" else real(script,*args,**kw)
            with mock.patch.object(superagent_bridge,"environment",side_effect=failed):
                self.assertEqual(self.repair("op-u%d"%n)[0],3)
            self.assertEqual(self.state("op-u%d"%n),"unknown")
            self.store.action_result(superagent_bridge.action_id("op-u%d"%n),"absent",{"reason":"test reset"})

    def test_a_timed_out_install_stays_unknown(self):
        real=superagent_bridge.environment
        def timed_out(script,*args,**kw):
            return (None,{"ok":False,"reason":"superagent-environment timed out"}) if args[0]=="install" else real(script,*args,**kw)
        with mock.patch.object(superagent_bridge,"environment",side_effect=timed_out):
            self.assertEqual(self.repair()[0],3)
        self.assertEqual((self.state(),self.status()),("unknown","unknown"))

    def test_status_confirms_only_health_from_the_granted_artifact(self):
        self.in_flight()
        self.run_component("install","--home",self.home,"--claude-dir",self.claude)
        original=(self.source/"agent_environment.py").read_bytes()
        self.upgrade_source()
        self.assertEqual(self.status(),"unknown")
        (self.source/"agent_environment.py").write_bytes(original)
        self.assertEqual(self.status(),"confirmed")

    def test_an_upgraded_component_does_not_widen_the_old_grant(self):
        self.upgrade_source()
        self.assertEqual(self.repair()[1]["error"],"current environment evidence differs from the grant")
        self.assertFalse(self.healthy())

    def test_a_component_swapped_after_the_snapshot_never_runs(self):
        marker=Path(self.home)/"swapped-artifact-ran"
        original=(self.source/"agent_environment.py").read_bytes()
        real=superagent_bridge.environment
        def swap_then_run(script,*args,**kw):
            if not marker.with_suffix(".swapped").exists():
                marker.with_suffix(".swapped").touch()
                self.upgrade_source(marker=str(marker))
            return real(script,*args,**kw)
        with mock.patch.object(superagent_bridge,"environment",side_effect=swap_then_run):
            reply=self.repair()[1]
        self.assertFalse(marker.exists())
        self.assertEqual(reply["status"],"confirmed")
        installed=Path(self.home)/".local/share/superagent/environment/agent_environment.py"
        self.assertEqual(installed.read_bytes(),original)

    def test_a_retry_rechecks_the_current_scope(self):
        self.in_flight()
        self.store.change_todo("todo-a",self.store.todo("todo-a")["revision"],next_action="a person changed the Todo")
        self.assertEqual(self.repair()[1]["error"],"environment repair lost authority")
        self.assertEqual((self.state(),self.healthy()),("unknown",False))

    def test_a_revoke_that_wins_the_race_stops_the_requeued_repair(self):
        self.in_flight()
        self.store.revoke_environment(self.grant)
        self.assertEqual(self.repair()[1]["error"],"environment repair is outside an active user grant")
        self.assertEqual((self.state(),self.healthy()),("unknown",False))

    def test_recovery_from_anomaly_to_receipt_holds_one_action_per_todo(self):
        self.store.bind("todo-a",{"address":"t1","core":"c","created_ms":1,"pid":1,"foreground_pid":1,"app":"w","session":None})
        brief=lambda:superagent_bridge.brief({"root":self.root,"todo":"todo-a"})["environment"]
        self.assertEqual([(g["id"],g["doctor"]["ok"]) for g in brief()],[(self.grant,False)])
        send=lambda op:call({"op":"send","root":self.root,"todo":"todo-a","target":"t1","operationId":op,
                             "revision":self.store.todo("todo-a")["revision"],"text":"finish"})
        self.in_flight()
        with mock.patch.object(superagent_bridge.HC,"send",return_value={"started":True}) as sent:
            self.assertEqual(send("op-s1")[1]["error"],"another action on this todo remains unresolved")
            completed=call({"op":"update","root":self.root,"todo":"todo-a","revision":self.store.todo("todo-a")["revision"],
                            "status":"completed","evidence":["tests"]})[1]
            self.assertEqual(completed["error"],"reconcile unknown actions before completing the todo")
            self.assertEqual(self.repair()[1]["status"],"confirmed")
            self.assertEqual([(g["id"],g["doctor"]["ok"]) for g in brief()],[(self.grant,True)])
            self.assertEqual(send("op-s2")[1]["status"],"confirmed")
            self.assertEqual(sent.call_count,1)

    def test_a_second_executor_waits_for_the_target_lock(self):
        g=self.store.row("SELECT * FROM environment_grants WHERE id=?",(self.grant,))
        with superagent_bridge.target_lock(g) as locked:
            self.assertTrue(locked)
            reply=self.repair()[1]
        self.assertEqual((reply["status"],reply["retryable"],self.healthy()),("failed",True,False))
        self.assertIsNone(self.store.row("SELECT id FROM actions WHERE kind='environment'"))

    def test_a_killed_parent_leaves_its_writer_holding_the_target_lock(self):
        pidfile=Path(self.home)/"writer.pid"
        cli=self.source/"agent_environment.py"
        cli.write_text(cli.read_text().replace("    write_atomic(*manifest)\n",
            "    write_atomic(*manifest)\n    Path(%r).write_text('%%d %%s\\n' %% (os.getpid(), HERE))\n    __import__('time').sleep(3)\n" % str(pidfile)))
        self.grant=self.grant_for()
        src=str(Path(superagent_bridge.__file__).parents[1])
        parent=subprocess.Popen([sys.executable,"-m","chief_time.superagent_bridge"],stdin=subprocess.PIPE,stdout=subprocess.DEVNULL,
                                env={**os.environ,"PYTHONPATH":src,"PYTHONDONTWRITEBYTECODE":"1"})
        parent.stdin.write(json.dumps({"op":"repair","root":self.root,"todo":"todo-a","target":self.grant,"operationId":"op-r1",
                                       "revision":self.store.todo("todo-a")["revision"]}).encode())
        parent.stdin.close()
        for _ in range(200):
            if pidfile.exists() and pidfile.read_text().endswith("\n"):
                break
            time.sleep(0.05)
        os.kill(parent.pid,signal.SIGKILL);parent.wait()
        pid,snapshot=pidfile.read_text().split(" ",1)
        writer,snapshot=int(pid),Path(snapshot.strip())
        self.assertEqual((snapshot.parent,snapshot.name.startswith("hoopoe-environment-")),(Path(tempfile.gettempdir()),True))
        self.addCleanup(shutil.rmtree,snapshot,True)
        self.assertTrue(alive(writer))
        g=self.store.row("SELECT * FROM environment_grants WHERE id=?",(self.grant,))
        with superagent_bridge.target_lock(g) as lock:
            self.assertIsNone(lock)
        self.assertEqual((self.status(),self.state()),("unknown","unknown"))
        reply=self.repair()[1]
        self.assertEqual((reply["status"],reply["retryable"]),("failed",True))
        for _ in range(400):
            if not alive(writer):
                break
            time.sleep(0.05)
        self.assertFalse(alive(writer))
        self.assertEqual((self.status(),self.healthy()),("confirmed",True))

    def test_another_profile_on_this_host_shares_the_target_lock(self):
        other=Store(str(Path(self.root).with_name("other-chief")))
        try:
            other.create_todo("todo-o","goal","acceptance",["environment"],auto=True)
            _,doctor,fingerprint=self.run_component("doctor","--home",self.home,"--claude-dir",self.claude)
            same=other.grant_environment("todo-o",platform.node(),"claude-code",self.home,self.claude,"install",doctor["version"],fingerprint)
            shared_claude={**same,"home":str(other.root)}
            for held in (same,shared_claude):
                with superagent_bridge.target_lock(held) as locked:
                    self.assertTrue(locked)
                    reply=self.repair()[1]
                self.assertEqual((reply["status"],reply["retryable"]),("failed",True))
            self.assertEqual(self.repair()[1]["status"],"confirmed")
        finally:
            other.close()
