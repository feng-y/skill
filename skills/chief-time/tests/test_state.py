import concurrent.futures
import sys
import tempfile
from pathlib import Path
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"src"))
from chief_time.store import Store, Conflict, decode, now
from chief_time.cli import tick
from chief_time.bridge import HCError


def binding(address="t1", pid=100, app="claude-code"):
    return {"address":address,"core":"core-test","created_ms":1,"pid":pid,
            "foreground_pid":pid,"app":app,"session":None}


class ChiefStateTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.s=Store(self.tmp.name)
        self.b=binding()
        self.g=self.s.activate(self.b,auto=True)["generation"]
        self.t=self.s.create_todo("a","deliver","actual artifact",["send","launch"],auto=True)
        self.w=binding("t2",200)
        self.s.bind("a",self.w)

    def tearDown(self):
        self.s.close()
        self.tmp.cleanup()

    def wake(self):
        w=self.s.prepare_wake(self.g)
        self.assertTrue(w)
        self.s.claim(w,self.g,turn=4)
        return w

    def prepare(self,w,key="act",todo="a",target=None):
        self.s.prepare_action(self.g,todo,self.s.todo(todo)["revision"],key,"send",target or self.w,{"message":"fix"},w)

    def test_claim_beats_late_delivery_and_duplicate(self):
        w=self.s.prepare_wake(self.g)
        self.assertEqual(1,len(self.s.claim(w,self.g,turn=4)))
        self.assertFalse(self.s.delivery(w,"uncertain",{"timeout":True}))
        with self.assertRaises(Conflict):self.s.claim(w,self.g)
        self.s.settle(w,self.g,"checked real outcome")
        self.assertIsNone(self.s.open_wake())
        self.assertEqual(1,len(self.s.snapshot()["outbox"]))

    def test_concurrent_wake_single_claim(self):
        def prepare(_):
            s=Store(self.tmp.name)
            try:return s.prepare_wake(self.g)
            finally:s.close()
        with concurrent.futures.ThreadPoolExecutor(max_workers=4) as e:
            rs=list(e.map(prepare,range(8)))
        self.assertEqual(1,sum(bool(v) for v in rs))
        w=next(v for v in rs if v)
        def claim(_):
            s=Store(self.tmp.name)
            try:s.claim(w,self.g);return True
            except Conflict:return False
            finally:s.close()
        with concurrent.futures.ThreadPoolExecutor(max_workers=4) as e:
            self.assertEqual(1,sum(e.map(claim,range(8))))

    def test_restart_preserves_unknown_and_requires_proof(self):
        w=self.s.prepare_wake(self.g)
        self.s.close();self.s=Store(self.tmp.name)
        self.s.recover_transport()
        self.assertEqual("uncertain",self.s.open_wake()["state"])
        self.assertIsNone(self.s.prepare_wake(self.g))
        self.s.claim(w,self.g)
        self.prepare(w);self.s.begin_action("act",self.g)
        self.s.close();self.s=Store(self.tmp.name)
        with self.assertRaises(Conflict):self.prepare(w)
        with self.assertRaises(Conflict):self.s.settle(w,self.g,"not sure")
        self.s.action_result("act","confirmed",{"proof":"native receipt"})
        self.s.settle(w,self.g,"resolved")

    def test_absence_allows_same_action_to_retry(self):
        w=self.wake()
        self.prepare(w);self.s.begin_action("act",self.g)
        self.s.action_result("act","absent",{"proof":"no external effect"})
        self.prepare(w);self.s.begin_action("act",self.g)
        self.s.action_result("act","confirmed",{"proof":"actual receipt"})
        with self.assertRaises(Conflict):self.prepare(w)
        self.s.settle(w,self.g,"complete")

    def test_manual_revocation_before_invoke(self):
        w=self.wake();self.prepare(w)
        self.s.change_todo("a",1,mode="manual")
        with self.assertRaises(Conflict):self.s.begin_action("act",self.g)
        self.assertEqual("cancelled",self.s.row("SELECT state FROM actions WHERE id='act'")["state"])
        self.s.settle(w,self.g,"human takeover")

    def test_inflight_survives_manual_takeover(self):
        w=self.wake();self.prepare(w);self.s.begin_action("act",self.g)
        self.s.set_mode("manual")
        self.s.action_result("act","confirmed",{"proof":"in-flight receipt"})
        with self.assertRaises(Conflict):self.prepare(w,key="new")
        self.s.settle(w,self.g,"stop new actions, account for old")

    def test_stale_generation_and_replacement(self):
        w=self.wake();self.prepare(w)
        self.s.set_mode("manual")
        new=self.s.activate(binding("t3",300,"codex"),auto=True,replace=True)
        self.assertEqual(self.g+1,new["generation"])
        with self.assertRaises(Conflict):self.s.claim(w,self.g)
        with self.assertRaises(Conflict):self.s.change_todo("a",1,generation=self.g,status="active")
        new_w=self.s.prepare_wake(new["generation"])
        self.assertNotEqual(new_w,w)
        self.assertEqual("abandoned",self.s.row("SELECT state FROM wakes WHERE id=?",(w,))["state"])

    def test_unknown_prevents_replacement(self):
        w=self.wake();self.prepare(w);self.s.begin_action("act",self.g)
        self.s.set_mode("manual")
        with self.assertRaises(Conflict):self.s.activate(binding("t3",300),auto=True,replace=True)
        self.s.action_result("act","absent",{"proof":"no delivery"})
        self.s.activate(binding("t3",300),auto=True,replace=True)

    def test_unknown_one_todo_does_not_block_another(self):
        self.s.create_todo("b","other","evidence",["send"],auto=True)
        b=binding("t3",300);self.s.bind("b",b)
        w=self.wake();self.prepare(w);self.s.begin_action("act",self.g)
        with self.assertRaises(Conflict):self.prepare(w,key="another")
        self.prepare(w,key="b-act",todo="b",target=b)
        self.s.begin_action("b-act",self.g)
        self.s.action_result("b-act","confirmed",{"proof":"sent"})
        self.s.settle(w,self.g,"B progressed; A awaits reconciliation",defer_unknown=True)
        self.assertEqual("unknown",self.s.row("SELECT state FROM actions WHERE id='act'")["state"])
        self.assertEqual(2,len(self.s.snapshot()["outbox"]))

    def test_unknown_turn_end_is_deferred_without_blocking_other_todos(self):
        self.s.create_todo("b","other","evidence",["send"],auto=True)
        b=binding("t3",300);self.s.bind("b",b)
        self.s.observe("a","t2",{"status":"done","turn":2})
        self.s.observe("b","t3",{"status":"done","turn":2})
        w=self.wake()
        self.prepare(w);self.s.begin_action("act",self.g)
        self.prepare(w,key="b-act",todo="b",target=b)
        self.s.begin_action("b-act",self.g)
        self.s.action_result("b-act","confirmed",{"proof":"sent"})
        self.s.settle(w,self.g,"B advanced; A must reconcile",defer_unknown=True)
        a=self.s.row("SELECT * FROM inbox WHERE todo_id='a' AND kind='worker.done'")
        self.assertFalse(a["settled"]);self.assertIsNone(a["wake_id"])
        self.assertTrue(self.s.row("SELECT settled FROM inbox WHERE todo_id='b' AND kind='worker.done'")["settled"])
        self.s.close();self.s=Store(self.tmp.name)
        self.assertIsNone(self.s.prepare_wake(self.g))
        self.s.create_todo("c","independent","proof",[],auto=True)
        w2=self.wake()
        self.assertEqual({"c"},{e["todo_id"] for e in self.s.events_for(w2)})
        self.s.settle(w2,self.g,"independent work inspected")
        self.s.action_result("act","confirmed",{"proof":"original correlated delivery"})
        w3=self.wake()
        self.assertIn(a["id"],{e["id"] for e in self.s.events_for(w3)})
        self.s.settle(w3,self.g,"original delivery confirmed without replay")
        self.assertEqual(2,len(self.s.rows("SELECT id FROM actions")))
        self.assertTrue(self.s.row("SELECT settled FROM inbox WHERE id=?",(a["id"],))["settled"])

    def test_older_unknown_send_does_not_dispose_a_new_turn_end(self):
        w=self.wake();self.prepare(w);self.s.begin_action("act",self.g)
        self.s.settle(w,self.g,"await read-back",defer_unknown=True)
        self.s.observe("a","t2",{"status":"done","turn":7})
        w2=self.wake()
        self.s.settle(w2,self.g,"new turn end also awaits read-back",defer_unknown=True)
        self.s.action_result("act","confirmed",{"proof":"older send"})
        w3=self.wake()
        with self.assertRaisesRegex(Conflict,"no disposition"):
            self.s.settle(w3,self.g,"older send cannot dispose new turn end")
        self.s.prepare_action(self.g,"a",self.s.todo("a")["revision"],"next","send",self.w,{"message":"actual next step"},w3)
        self.s.begin_action("next",self.g)
        self.s.action_result("next","confirmed",{"proof":"new send"})
        self.s.settle(w3,self.g,"new work dispatched")

    def test_reconciliation_timer_keeps_original_event_without_repeated_wakes(self):
        self.s.observe("a","t2",{"status":"done","turn":2})
        w=self.wake();self.prepare(w);self.s.begin_action("act",self.g)
        self.s.settle(w,self.g,"await read-back",defer_unknown=True)
        self.assertIsNone(self.s.prepare_wake(self.g))
        self.assertEqual(1,len(self.s.ensure_followups(delay=10,stamp=100)))
        self.assertEqual(0,len(self.s.ensure_followups(delay=10,stamp=100)))
        self.assertEqual(1,self.s.fire_timers(110))
        w2=self.wake()
        self.assertEqual(["timer.due"],[e["kind"] for e in self.s.events_for(w2)])
        self.s.settle(w2,self.g,"receipt still unavailable",defer_unknown=True)
        self.assertEqual(1,len(self.s.rows("SELECT id FROM inbox WHERE todo_id='a' AND kind='worker.done' AND settled=0")))
        self.assertEqual(0,len(self.s.rows("SELECT id FROM inbox WHERE kind='timer.due' AND settled=0")))
        self.assertIsNone(self.s.prepare_wake(self.g))
        self.assertEqual(1,len(self.s.ensure_followups(delay=10,stamp=120)))
        self.s.action_result("act","absent",{"proof":"external effect not performed"})
        self.assertEqual(0,self.s.fire_timers(130))
        w3=self.wake()
        with self.assertRaisesRegex(Conflict,"no disposition"):
            self.s.settle(w3,self.g,"cannot pretend absence is success")
        self.prepare(w3);self.s.begin_action("act",self.g)
        self.s.action_result("act","confirmed",{"proof":"retry sent after absence proved"})
        self.s.settle(w3,self.g,"reconciled and advanced")

    def test_timers_dedupe_and_events_during_wake(self):
        w=self.wake()
        self.s.timer("timer1","a",10,{"reason":"check"})
        self.assertEqual(1,self.s.fire_timers(10))
        self.assertEqual(0,self.s.fire_timers(11))
        self.s.settle(w,self.g,"initial")
        w2=self.s.prepare_wake(self.g)
        self.assertEqual(["timer:timer1"],[r["id"] for r in self.s.claim(w2,self.g)])
        self.s.settle(w2,self.g,"follow-up")

    def test_recovery_same_wake_no_replay(self):
        w=self.wake();self.prepare(w);self.s.begin_action("act",self.g)
        self.s.recover_running(w,self.g,"observed ended control turn")
        self.assertTrue(self.s.resume_claimed(w,self.g))
        self.s.claim(w,self.g,turn=5)
        with self.assertRaises(Conflict):self.prepare(w)
        self.s.action_result("act","confirmed",{"proof":"found original effect"})
        self.s.settle(w,self.g,"recovered")
        self.assertEqual(1,len(self.s.rows("SELECT * FROM actions")))

    def test_done_is_observation_not_acceptance(self):
        self.s.observe("a","t2",{"status":"done","turn":2})
        self.s.observe("a","t2",{"status":"done","turn":2})
        self.assertEqual("pending",self.s.todo("a")["status"])
        self.assertEqual(1,len(self.s.rows("SELECT id FROM inbox WHERE kind='worker.done'")))
        with self.assertRaises(Conflict):self.s.change_todo("a",1,generation=self.g,status="completed")
        self.s.change_todo("a",1,generation=self.g,status="completed",evidence=["test artifact"])

    def test_first_observed_idle_worker_requires_a_disposition(self):
        # A worker may have been idle for a long time before it was bound.
        observed={"status":"idle","turn":7}
        self.s.observe("a","t2",observed)
        self.s.observe("a","t2",observed)
        events=self.s.rows("SELECT * FROM inbox WHERE kind='worker.ready' AND todo_id='a'")
        self.assertEqual(1,len(events))
        self.assertEqual("t2",decode(events[0]["payload"])["address"])
        wake=self.wake()
        with self.assertRaisesRegex(Conflict,"no disposition"):
            self.s.settle(wake,self.g,"already idle")
        self.prepare(wake)
        self.s.begin_action("act",self.g)
        self.s.action_result("act","confirmed",{"started":True})
        self.s.settle(wake,self.g,"dispatched actual work")
        self.s.observe("a","t2",observed)
        self.assertIsNone(self.s.prepare_wake(self.g))

    def test_blocked_worker_requires_an_explicit_recovery_condition(self):
        self.s.observe("a","t2",{"status":"blocked","turn":7})
        wake=self.wake()
        with self.assertRaisesRegex(Conflict,"no disposition"):
            self.s.settle(wake,self.g,"worker is blocked")
        self.s.change_todo("a",1,generation=self.g,status="blocked",next_action="inspect current facts")
        with self.assertRaisesRegex(Conflict,"recovery condition"):
            self.s.settle(wake,self.g,"still blocked")
        self.s.change_todo("a",2,generation=self.g,next_action="await user's SSO login")
        self.s.settle(wake,self.g,"blocked on the user's SSO login")

    def test_idle_after_working_is_a_turn_end_event(self):
        self.s.observe("a","t2",{"status":"working","turn":2})
        self.s.observe("a","t2",{"status":"idle","turn":2})
        event=self.s.row("SELECT kind,payload FROM inbox WHERE todo_id='a' AND kind='worker.done'")
        self.assertEqual("worker.done",event["kind"])
        self.assertEqual("idle",decode(event["payload"])["status"])
        self.assertEqual("pending",self.s.todo("a")["status"])
        wake=self.s.prepare_wake(self.g)
        self.assertIsNotNone(wake)
        self.assertIn("worker.done",[e["kind"] for e in self.s.claim(wake,self.g)])

    def test_settle_refuses_a_summary_only_turn_end(self):
        self.s.observe("a","t2",{"status":"working","turn":2})
        self.s.observe("a","t2",{"status":"idle","turn":2})
        wake=self.s.prepare_wake(self.g)
        self.s.claim(wake,self.g)
        with self.assertRaisesRegex(Conflict,"no disposition"):
            self.s.settle(wake,self.g,"t2 turn ended; nothing else")
        self.s.change_todo("a",1,generation=self.g,status="reviewing",next_action="review the turn-end evidence")
        self.s.timer("wait-review","a",now()+60,{"reason":"review the turn-end evidence"})
        self.s.settle(wake,self.g,"t2 turn ended; review scheduled")

    def test_an_old_timer_does_not_mask_a_new_turn_end(self):
        self.s.timer("old-wait","a",now()+900,{"reason":"earlier fallback"})
        self.s.observe("a","t2",{"status":"working","turn":2})
        self.s.observe("a","t2",{"status":"idle","turn":2})
        wake=self.s.prepare_wake(self.g)
        self.s.claim(wake,self.g)
        with self.assertRaisesRegex(Conflict,"no disposition"):
            self.s.settle(wake,self.g,"t2 turn ended; old wait still pending")
        self.s.change_todo("a",1,generation=self.g,status="reviewing",next_action="review this turn end")
        self.s.timer("new-wait","a",now()+60,{"reason":"review this turn end"})
        self.s.settle(wake,self.g,"t2 turn ended; review scheduled")

    def test_a_prepared_action_does_not_count_as_a_disposition(self):
        w1=self.wake();self.prepare(w1)
        self.s.db.execute("UPDATE wakes SET state='abandoned' WHERE id=?",(w1,))
        self.s.observe("a","t2",{"status":"working","turn":2})
        self.s.observe("a","t2",{"status":"idle","turn":2})
        wake=self.s.prepare_wake(self.g)
        self.s.claim(wake,self.g)
        with self.assertRaisesRegex(Conflict,"unresolved action"):
            self.s.settle(wake,self.g,"t2 turn ended; old action prepared")
        self.s.cancel_action("act","test cleanup")
        self.s.change_todo("a",1,generation=self.g,status="reviewing",next_action="review this turn end")
        self.s.timer("new-wait","a",now()+60,{"reason":"review this turn end"})
        self.s.settle(wake,self.g,"t2 turn ended; review scheduled")

    def test_a_confirmed_action_from_an_earlier_wake_is_not_this_turn_end_disposition(self):
        w1=self.wake();self.prepare(w1)
        self.s.begin_action("act",self.g)
        self.s.action_result("act","confirmed",{"started":True})
        self.s.settle(w1,self.g,"dispatched earlier")
        self.s.observe("a","t2",{"status":"working","turn":2})
        self.s.observe("a","t2",{"status":"idle","turn":2})
        wake=self.s.prepare_wake(self.g)
        self.s.claim(wake,self.g)
        with self.assertRaisesRegex(Conflict,"no disposition"):
            self.s.settle(wake,self.g,"t2 turn ended; earlier dispatch is not enough")
        self.s.change_todo("a",1,generation=self.g,status="reviewing",next_action="review this turn end")
        self.s.timer("new-wait","a",now()+60,{"reason":"review this turn end"})
        self.s.settle(wake,self.g,"t2 turn ended; review scheduled")

    def test_a_new_timer_alone_does_not_dispose_a_pending_turn_end(self):
        self.s.observe("a","t2",{"status":"working","turn":2})
        self.s.observe("a","t2",{"status":"idle","turn":2})
        wake=self.s.prepare_wake(self.g)
        self.s.claim(wake,self.g)
        self.s.timer("new-wait","a",now()+60,{"reason":"wait without a decision"})
        with self.assertRaisesRegex(Conflict,"no disposition"):
            self.s.settle(wake,self.g,"timer is not a disposition")

    def test_a_blocked_status_needs_a_recovery_condition(self):
        self.s.observe("a","t2",{"status":"working","turn":2})
        self.s.observe("a","t2",{"status":"idle","turn":2})
        wake=self.s.prepare_wake(self.g)
        self.s.claim(wake,self.g)
        self.s.change_todo("a",1,generation=self.g,status="blocked",next_action="inspect current facts")
        with self.assertRaisesRegex(Conflict,"recovery condition"):
            self.s.settle(wake,self.g,"blocked without a condition")
        self.s.change_todo("a",2,generation=self.g,next_action="wait for the user's credential")
        self.s.settle(wake,self.g,"blocked on the user's credential")

    def test_a_send_to_another_worker_does_not_dispose_this_turn_end(self):
        other=binding("t3",300)
        self.s.bind("a",other)
        self.s.observe("a","t2",{"status":"working","turn":2})
        self.s.observe("a","t2",{"status":"idle","turn":2})
        wake=self.s.prepare_wake(self.g)
        self.s.claim(wake,self.g)
        self.s.prepare_action(self.g,"a",1,"other-worker","send",other,{"message":"unrelated"},wake)
        self.s.begin_action("other-worker",self.g)
        self.s.action_result("other-worker","confirmed",{"started":True})
        with self.assertRaisesRegex(Conflict,"no disposition"):
            self.s.settle(wake,self.g,"another Worker was messaged")

    def test_an_unrelated_confirmed_action_does_not_dispose_a_turn_end(self):
        self.s.observe("a","t2",{"status":"working","turn":2})
        self.s.observe("a","t2",{"status":"idle","turn":2})
        wake=self.s.prepare_wake(self.g)
        self.s.claim(wake,self.g)
        self.s.prepare_action(self.g,"a",1,"launch-elsewhere","launch",
                              {"cwd":"/tmp/other","machine":None},{"argv":["/bin/true"]},wake)
        self.s.begin_action("launch-elsewhere",self.g)
        self.s.action_result("launch-elsewhere","confirmed",{"started":True})
        with self.assertRaisesRegex(Conflict,"no disposition"):
            self.s.settle(wake,self.g,"an unrelated launch is not a disposition")

    def test_identity_rebind_invalidates_prepared(self):
        w=self.wake();self.prepare(w)
        self.s.bind("a",binding("t2",201))
        with self.assertRaises(Conflict):self.s.begin_action("act",self.g)
        with self.assertRaises(Conflict):self.prepare(w,key="old")

    def test_scope_and_stale_revision(self):
        self.s.create_todo("manual","manual","proof",[],auto=False)
        w=self.wake()
        with self.assertRaises(Conflict):self.s.prepare_action(self.g,"a",0,"stale","send",self.w,{},w)
        with self.assertRaises(Conflict):self.s.prepare_action(self.g,"manual",1,"bad","send",self.w,{},w)
        with self.assertRaises(Conflict):self.s.change_todo("a",1,generation=self.g,authority=[])

    def test_completion_retires_pending_events_and_timers(self):
        w=self.wake()
        self.s.event("late","a","worker.done",{"turn":2})
        self.s.timer("future","a",100,{"reason":"follow up"})
        self.s.change_todo("a",1,generation=self.g,status="completed",evidence=["actual proof"])
        self.assertEqual(0,self.s.fire_timers(101))
        self.assertIsNone(self.s.next_timer_due())
        self.assertEqual(1,self.s.row("SELECT cancelled FROM timers WHERE id='future'")["cancelled"])
        self.assertEqual("todo terminal: completed",self.s.row("SELECT disposition FROM inbox WHERE id='late'")["disposition"])
        self.s.settle(w,self.g,"verified")
        self.s.observe("a","t2",{"status":"done","turn":3})
        self.assertEqual([],self.s.snapshot()["pending"])
        with self.assertRaises(Conflict):self.s.timer("new","a",200,{})

    def test_terminal_events_retired_when_unclaimed_wake_released(self):
        w=self.s.prepare_wake(self.g)
        self.s.change_todo("a",1,status="completed",evidence=["human verified"])
        self.s.delivery(w,"not_sent",{"proof":"never sent"})
        self.s.event("arrived-late","a","worker.done",{})
        self.assertEqual([],self.s.snapshot()["pending"])
        self.assertEqual(2,len(self.s.rows("SELECT id FROM inbox WHERE settled=1 AND disposition IS NOT NULL")))

    def test_memory_persists_but_does_not_grant_authority(self):
        self.s.note("m","lesson","a","check real evidence","review/1")
        self.s.close();self.s=Store(self.tmp.name)
        self.assertEqual("check real evidence",self.s.row("SELECT body FROM memory WHERE id='m'")["body"])
        with self.assertRaises(Conflict):self.s.note("bad","authority","a","merge","inference")

    def test_paused_events_not_lost(self):
        self.s.change_todo("a",1,mode="paused")
        self.assertIsNone(self.s.prepare_wake(self.g))
        self.s.change_todo("a",2,mode="auto")
        w=self.s.prepare_wake(self.g)
        self.assertEqual(3,len(self.s.claim(w,self.g)))

    def test_driver_does_not_wake_busy_or_retry_unclaimed_unknown(self):
        class FakeHC:
            def __init__(self):self.status="working";self.sends=0
            def checked(self,b):return {"status":{"state":self.status},"turn":4}
            def observe(self,b):return {"status":"working","turn":1}
            def call(self,*args,**kwargs):
                assert args[0]=="read"
                return {"text":"Ask Codex to do anything"}
            def send(self,b,message):
                self.sends+=1
                raise HCError("transport interrupted")
        h=FakeHC()
        self.assertEqual("busy",tick(self.s,h)["state"]);self.assertEqual(0,h.sends)
        h.status="done"
        tick(self.s,h);self.assertEqual(1,h.sends)
        self.assertEqual("uncertain",self.s.open_wake()["state"])
        tick(self.s,h);self.assertEqual(1,h.sends)

    def test_driver_recovers_claimed_turn(self):
        w=self.wake()
        class FakeHC:
            def __init__(self):self.sends=[]
            def checked(self,b):return {"status":{"state":"done"},"turn":5}
            def observe(self,b):return {"status":"working","turn":1}
            def call(self,*args,**kwargs):return {"text":""}
            def send(self,b,message):
                self.sends.append(message);return {"turn":5,"started":True}
        h=FakeHC()
        tick(self.s,h)
        self.assertEqual(1,len(h.sends))
        self.assertIn(w,h.sends[0])
        self.assertEqual("awaiting",self.s.open_wake()["state"])
        self.assertEqual(1,self.s.open_wake()["recoveries"])
        tick(self.s,h);self.assertEqual(1,len(h.sends))



class MultipleDecisions(unittest.TestCase):
    def test_second_ask_waits_behind_the_first_and_a_scope_change_supersedes_both(self):
        with tempfile.TemporaryDirectory() as d:
            s=Store(Path(d)/"p");g=s.activate({"address":"t1"},auto=True)["generation"]
            s.create_todo("w","goal","proof",[],auto=True)
            first=s.ask("w",1,g,"Q1","basis")["decision_id"]
            t=s.ask("w",2,g,"Q2","basis")
            self.assertEqual((first,"blocked"),(t["decision_id"],t["status"]))
            t=s.answer("w",3,first,"yes")
            self.assertEqual(("Q2","blocked"),(t["decision"],t["status"]))
            s.ask("w",4,g,"Q3","basis")
            s.change_todo("w",5,goal="new goal")
            self.assertEqual([],s.open_decisions("w"))
            self.assertIsNone(s.todo("w")["decision"])
            s.close()


if __name__=="__main__":
    unittest.main()
