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
