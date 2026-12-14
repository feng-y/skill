import json,os,sys,time
from chief_time.store import Store,decode,now
from chief_time.bridge import HC,action_key
from chief_time import group,retirement
root=os.environ["ROOT"]; s=Store(root+"/real5"); h=HC()
p=s.profile(); g=p["generation"]
wake=s.open_wake()
if not wake:
    wake=s.prepare_wake(g); assert wake
    s.claim(wake,g,p.get("turn") or 0)
else:
    wake=wake["id"]
t=s.todo("retirecheck2"); worker=s.workers()[0]; b=worker["binding"]
intent={"message":"Write exactly RETIRE_READY to /tmp/chief-closedloop-FeXdBI/work/scenario-retire-6.txt and reply exactly RETIRE_DONE."}
key=action_key("retirecheck2",t["revision"],"send",{"member_id":worker["worker_id"]},intent)
s.prepare_action(g,"retirecheck2",t["revision"],key,"send",b,intent,wake)
admitted=s.begin_action(key,g)
r=h.send(admitted["target"],group.marked(intent["message"],"chief-msg",key))
assert isinstance(r,dict) and r.get("started") is True,r
s.action_result(key,"confirmed",r)
s.settle(wake,g,"real send confirmed; acceptance pending")
print("action",key,"receipt",json.dumps(r))
for _ in range(120):
    o=h.observe(b)
    if o.get("status")=="done" and o.get("turn",0)>=1:break
    time.sleep(1)
else:raise SystemExit("worker did not finish")
time.sleep(1)
print("sync",group.sync(s,h))
worker=s.workers()[0]; reply=s.row("SELECT * FROM group_native WHERE todo_id='retirecheck2' AND relation=? AND kind='native_reply'",("chief-msg:"+key,))
assert reply,"correlated reply missing"
print("reply",reply["id"],repr(reply["body"]),"session",reply["session_id"])
print("worker native_session",s.row("SELECT native_session FROM workers WHERE todo_id='retirecheck2'")["native_session"])
t=s.todo("retirecheck2")
s.change_todo("retirecheck2",t["revision"],generation=g,status="completed",
              evidence=["independent file read", "native reply"],delivery=reply["id"])
ret=s.row("SELECT * FROM actions WHERE kind='retire' AND todo_id=?",(t["id"],))
assert ret,"retirement not prepared"
print("retire intent",json.dumps(decode(ret["intent"])))
for _ in range(30):
    retirement.advance(s,h)
    cur=s.row("SELECT state,receipt FROM actions WHERE id=?",(ret["id"],))
    if cur["state"]=="confirmed":break
    time.sleep(1)
cur=s.row("SELECT state,receipt FROM actions WHERE id=?",(ret["id"],))
print("retire state",cur["state"],"receipt",cur["receipt"])
print("workers left",len(s.workers(active_only=False)))
print("binding_history",[dict(r) for r in s.rows("SELECT reason,native_session FROM binding_history")])
assert cur["state"]=="confirmed",cur
receipt=decode(cur["receipt"]);assert receipt["exit_code"]==0 and receipt["state"]=="finished",receipt
assert receipt["session_id"]=="codex:id:"+reply["session_id"],receipt
assert not s.workers(active_only=False)
open(root+"/retire-real-result-6.json","w").write(json.dumps({"action":key,"send_receipt":r,"reply":reply["id"],"reply_body":reply["body"],"session_id":reply["session_id"],"retire_intent":decode(ret["intent"]),"retire_receipt":receipt},ensure_ascii=False,indent=2))
print("OK")
s.close()
