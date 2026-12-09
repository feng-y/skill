import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

SRC=Path(__file__).resolve().parents[1]/"src"
sys.path.insert(0,str(SRC))
from chief_time.store import Store
from chief_time.bridge import HC
from chief_time import group as g, mcp, spool

FAKE_HC='''#!%s
import base64,json,os,subprocess,sys
path=os.environ["FAKE_HC_STATE"];state=json.load(open(path))
a=sys.argv[1:]
def done(v):print(json.dumps(v));sys.exit(0)
def fail(kind):print(json.dumps({"error":{"message":kind,"kind":kind}}),file=sys.stderr);sys.exit(1)
if a[0]=="get":
    t=state["terminals"].get(a[1])
    done(t) if t else fail("not_found")
if a[:2]==["server","status"]:done({"core":{"id":"core-local"}})
if a[:2]==["machine","ls"]:done({"machines":[{"name":"m1","id":"core-m1","state":"connected"}]})
if a[0]=="ls":done({"terminals":[{"address":k,"state":v["state"]} for k,v in state["terminals"].items()]})
if a[0]=="label":done({})
if a[0]=="send":done({"started":True})
if a[0]=="exec":
    p=subprocess.run(a[a.index("--")+1:],capture_output=True)
    done({"code":p.returncode,"stdout":base64.b64encode(p.stdout).decode(),"truncated":False,"timed_out":False})
fail("unsupported")
'''


def binding(address,core="core-local",created=1,pid=123):
    return {"address":address,"core":core,"created_ms":created,"pid":pid,"foreground_pid":pid+1,"app":"claude-code","session":None}


def terminal(address,labels,created=1,pid=123,state="idle"):
    return {"address":address,"state":"live","reported":True,"created_ms":created,"pid":pid,"cwd":"/w",
            "foreground":{"pid":pid+1,"cwd":"/w"},"status":{"app":"claude-code","state":state},"turn":3,"labels":labels}


class McpTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();base=Path(self.tmp.name)
        self.root=str(base/"chief");self.home=base/"home";self.home.mkdir()
        hc=base/"hc";hc.write_text(FAKE_HC%sys.executable);hc.chmod(0o755)
        session=base/"hc-session";session.write_text("#!/bin/sh\nexit 0\n");session.chmod(0o755)
        self.state=base/"hc.json"
        self.env={"CHIEF_HC":str(hc),"CHIEF_HC_SESSION":str(session),"FAKE_HC_STATE":str(self.state),
                  "HOME":str(self.home),"PYTHONPATH":str(SRC)}
        s=Store(self.root)
        self.pid=s.profile()["id"]
        self.gen=s.activate(binding("t1"),auto=True)["generation"]
        s.create_todo("a","one","proof",["send"],auto=True)
        s.create_todo("b","two","proof",["send"],auto=True)
        s.bind("a",binding("t2",pid=200))
        s.bind("b",binding("m1/w9",core="core-m1",created=7,pid=77))
        self.wa=s.row("SELECT worker_id FROM workers WHERE todo_id='a'")["worker_id"]
        self.wb=s.row("SELECT worker_id FROM workers WHERE todo_id='b'")["worker_id"]
        s.close()
        self.terminals={
            "t1":terminal("t1",{"chief.profile":self.pid,"chief.role":"controller","chief.member":self.pid}),
            "t2":terminal("t2",{"chief.profile":self.pid,"chief.role":"worker","chief.member":self.wa,"chief.todo":"a"},pid=200),
            "t5":terminal("t5",{}),
            "w9":terminal("w9",{"chief.profile":self.pid,"chief.role":"worker","chief.member":self.wb,"chief.todo":"b"},created=7,pid=77),
            "m1/w9":terminal("w9",{"chief.profile":self.pid,"chief.role":"worker","chief.member":self.wb,"chief.todo":"b"},created=7,pid=77)}
        self.save()

    def tearDown(self):
        self.tmp.cleanup()

    def save(self):
        self.state.write_text(json.dumps({"terminals":self.terminals}))

    def rpc(self,term,method,params=None,root=None):
        with patch.dict(os.environ,{**self.env,"HC_TERMINAL_ID":term}):
            return mcp.respond(root or self.root,{"jsonrpc":"2.0","id":1,"method":method,"params":params or {}})

    def names(self,term,root=None):
        return [t["name"] for t in self.rpc(term,"tools/list",root=root)["tools"]]

    def test_stdio_framing_through_the_real_cli(self):
        lines=[{"jsonrpc":"2.0","id":1,"method":"initialize","params":{"protocolVersion":"2025-06-18","capabilities":{},"clientInfo":{"name":"t","version":"0"}}},
               {"jsonrpc":"2.0","method":"notifications/initialized"},
               {"jsonrpc":"2.0","id":2,"method":"ping"},
               {"jsonrpc":"2.0","id":3,"method":"tools/list"},
               {"jsonrpc":"2.0","id":4,"method":"tools/call","params":{"name":"update_todo","arguments":{"todo":"a","revision":1,"generation":self.gen+9,"status":"active"}}},
               {"jsonrpc":"2.0","id":5,"method":"tools/call","params":{"name":"set_wake","arguments":{"id":"f1","todo":"a","seconds":60,"note":"-check tests","generation":self.gen}}},
               {"jsonrpc":"2.0","id":6,"method":"tools/call","params":{"name":"message_chief","arguments":{"message":"x","kind":"help"}}}]
        p=subprocess.run([sys.executable,"-m","chief_time","--root",self.root,"mcp"],input="".join(json.dumps(m)+"\n" for m in lines),
                         capture_output=True,text=True,env={**os.environ,**self.env,"HC_TERMINAL_ID":"t1"},timeout=60)
        out=[json.loads(l) for l in p.stdout.splitlines()]
        self.assertEqual([1,2,3,4,5,6],[r["id"] for r in out])
        self.assertEqual("2025-06-18",out[0]["result"]["protocolVersion"])
        self.assertEqual({"tools":{}},out[0]["result"]["capabilities"])
        self.assertEqual(mcp.INSTRUCTIONS["chief"],out[0]["result"]["instructions"])
        self.assertEqual({},out[1]["result"])
        self.assertEqual(22,len(out[2]["result"]["tools"]))
        self.assertEqual({"content":[{"type":"text","text":'{"error": "stale or unbound chief generation"}'}],"isError":True},out[3]["result"])
        self.assertEqual({"timer":"f1"},json.loads(out[4]["result"]["content"][0]["text"]))
        self.assertFalse(out[4]["result"]["isError"])
        self.assertEqual(-32602,out[5]["error"]["code"])
        s=Store(self.root)
        self.assertEqual("-check tests",json.loads(s.row("SELECT payload FROM timers WHERE id='f1'")["payload"])["reason"])
        s.close()

    def test_install_mcp_dry_run_names_the_runtime_commands(self):
        p=subprocess.run([sys.executable,"-m","chief_time","install-mcp","--runtime","claude","--root",self.root,"--dry-run"],
                         capture_output=True,text=True,env={**os.environ,**self.env},timeout=60)
        server=[sys.executable,"-m","chief_time","--root",str(Path(self.root).resolve()),"mcp"]
        self.assertEqual([{"argv":["claude","mcp","remove","--scope","user","chief-time"],"ran":False},
                          {"argv":["claude","mcp","add","--scope","user","chief-time","--",*server],"ran":False}],json.loads(p.stdout)["steps"])

    def test_catalog_follows_verified_role(self):
        self.assertEqual(["todos","read_todo","topics","claim_wake","settle_wake","create_todo","advance_todo","edit_plan",
                          "update_todo","confirm_spec","message_todo","reply_worker","run_builds","rook_act","ask_user",
                          "set_waiting","close_waiting","watch_todos","set_wake","update_topic_brief","save_memory","group_message"],
                         self.names("t1"))
        self.assertEqual(["message_chief","read_mail"],self.names("t2"))
        other=str(Path(self.tmp.name)/"elsewhere")
        self.assertEqual(["message_chief"],self.names("w9",root=other))
        self.assertIn("spooled",self.rpc("w9","tools/list",root=other)["tools"][0]["description"])
        self.assertEqual([],self.names("t5"))
        self.assertEqual(mcp.INSTRUCTIONS[None],self.rpc("t5","initialize")["instructions"])
        self.terminals["t6"]=self.terminals["t1"];self.save()
        self.assertEqual([],self.names("t6"))

    def test_tool_argv_contract(self):
        seen=[]
        def run(root,argv,stdin):
            seen.append((argv,stdin));return 0,'{"ok": true}',""
        tools={t.name:t for t in mcp.catalog("chief")}
        def argv(name,**a):
            seen.clear();r=mcp.call(self.root,tools[name],a,run);self.assertFalse(r["isError"]);return seen[:]
        self.assertEqual([(["settle","--generation=4","--notice=Fixed it","--quiet","--","w1","- done"],None)],
                         argv("settle_wake",wake="w1",generation=4,summary="- done",notice="Fixed it",quiet=True))
        self.assertEqual([(["launch","--cwd=/w","--argv-json=[\"claude\"]","--on=m1","--generation=4","--revision=2","--","a"],None)],
                         argv("run_builds",todo="a",cwd="/w",argv=["claude"],on="m1",generation=4,revision=2))
        self.assertEqual([(["timer","--generation=4","--topic=T","--","f","-","30","n"],None)],
                         argv("set_wake",id="f",seconds=30,note="n",topic="T",generation=4))
        self.assertEqual([(["note","--generation=4","--","m","lesson","topic:T","body","src"],None)],
                         argv("save_memory",id="m",kind="lesson",body="body",source="src",topic_only_topic="T",generation=4))
        self.assertEqual([(["rook-create","--generation=4","--wake=w1","--","-"],'{"title": "x", "topic": {"brief": "b"}}')],
                         argv("create_todo",spec={"title":"x","topic":{"brief":"b"}},generation=4,wake="w1"))
        self.assertEqual([(["rook-update","--generation=4","--","RK-1","-"],'{"plan": "p", "evidence": ["e"]}')],
                         argv("edit_plan",todo="RK-1",plan="p",evidence=["e"],generation=4))
        self.assertEqual([(["mention","--generation=4","--revision=2","--intent-ref=r2","--","@a","go"],None)],
                         argv("message_todo",to="a",message="go",generation=4,revision=2,intent_ref="r2"))
        self.assertEqual([(["topic-show","--advance","--generation=4","--wake=w1","--","T"],None)],
                         argv("topics",topic="T",advance=True,generation=4,wake="w1"))
        self.assertEqual([(["wait","--due=600","--generation=4","--revision=2","--","a","user confirms the release window"],None)],
                         argv("set_waiting",todo="a",condition="user confirms the release window",due_seconds=600,generation=4,revision=2))
        self.assertEqual([(["wait-close","--generation=4","--message=g1","--","a"],None)],argv("close_waiting",todo="a",generation=4,message="g1"))
        self.assertEqual([(["watch","--topic=T","--generation=4","--","a","b"],None)],argv("watch_todos",todos=["a","b"],topic="T",generation=4))
        self.assertEqual([(["update","--revision=2","--generation=4","--evidence=e1","--evidence=e2","--","a"],None)],
                         argv("update_todo",todo="a",revision=2,generation=4,evidence=["e1","e2"]))
        self.assertEqual([(["inspect","--","RK-1"],None),(["rook-show","--refresh","--","RK-1"],None)],argv("read_todo",todo="RK-1",refresh_rook=True))
        r=mcp.call(self.root,tools["claim_wake"],{"wake":"w1"},run)
        self.assertEqual({"content":[{"type":"text","text":"missing required argument: generation"}],"isError":True},r)
        self.assertEqual({"content":[{"type":"text","text":"missing required argument: generation"}],"isError":True},
                         mcp.call(self.root,tools["update_todo"],{"todo":"a","revision":1,"generation":None,"status":"cancelled"},run),
                         "a null generation never reaches the CLI's user path")

    def test_read_todo_returns_both_reads(self):
        r=self.call_cli("t1","read_todo",todo="a")
        body=json.loads(r["content"][0]["text"])
        self.assertFalse(r["isError"])
        self.assertEqual("a",body["todo"]["todo"]["id"])
        self.assertEqual({"error":"no Rook account configured; the user runs rook-account first"},body["rook"])

    def call_cli(self,term,name,root=None,**args):
        return self.rpc(term,"tools/call",{"name":name,"arguments":args},root=root)

    def test_local_worker_message_creates_worker_post(self):
        r=self.call_cli("t2","message_chief",message="Need a choice",kind="help")
        self.assertFalse(r["isError"],r)
        mid=json.loads(r["content"][0]["text"])["message_id"]
        s=Store(self.root)
        e=s.row("SELECT todo_id,kind,payload FROM inbox WHERE id=?",("post:"+mid,))
        self.assertEqual(("a","worker.post"),(e["todo_id"],e["kind"]))
        self.assertEqual({"message_id":mid,"worker_id":self.wa,"address":"t2","kind":"help","relation":None},json.loads(e["payload"]))
        self.assertEqual("Need a choice",s.row("SELECT body FROM group_native WHERE id=?",(mid,))["body"])
        s.close()

    def sync(self):
        with patch.dict(os.environ,self.env):
            s=Store(self.root)
            try:
                g.sync(s,HC())
                return s.rows("SELECT n.body,i.todo_id,i.payload FROM inbox i JOIN group_native n ON i.id='post:'||n.id WHERE i.kind='worker.post'")
            finally:s.close()

    def test_remote_spool_is_ingested_once_for_the_exact_binding(self):
        other=str(Path(self.tmp.name)/"elsewhere")
        r=self.call_cli("w9","message_chief",root=other,message="Remote evidence",kind="progress")
        self.assertFalse(r["isError"],r)
        spooled=json.loads(r["content"][0]["text"])
        self.assertEqual("spooled",spooled["state"])
        record=json.loads((self.home/".local/state/chief/spool"/self.pid/(spooled["message_id"]+".json")).read_text())
        self.assertEqual({"address":"w9","created_ms":7,"pid":77,"foreground_pid":78,"member":self.wb,"profile":self.pid},record["terminal"])
        posts=self.sync()
        self.assertEqual(1,len(posts))
        self.assertEqual(("Remote evidence","b"),(posts[0]["body"],posts[0]["todo_id"]))
        self.assertEqual("m1/w9",json.loads(posts[0]["payload"])["address"])
        self.assertEqual(1,len(self.sync()))
        again=self.call_cli("w9","message_chief",root=other,message="Remote evidence",kind="progress")
        self.assertEqual(spooled["message_id"],json.loads(again["content"][0]["text"])["message_id"])
        with patch.dict(os.environ,{"HOME":str(self.home)}):
            for i,(k,v) in enumerate((("created_ms",8),("pid",99),("profile","f"*32),("member",self.wa))):
                forged={**record,"message_id":str(i)*32,"body":"forged "+k,"terminal":{**record["terminal"],k:v}}
                spool.write(self.pid,forged)
        self.assertEqual(["Remote evidence"],[p["body"] for p in self.sync()])


if __name__=="__main__":
    unittest.main()
