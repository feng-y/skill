"""P0 lifecycle primitives: explicit batch adoption, managed Worker worktrees, recovery plans.

hc owns execution facts, Git owns checkout facts, Store owns transitions.
Nothing here launches, kills, force-removes or retries.
"""
import os
from pathlib import Path
import re
import shlex
import subprocess

from .store import Conflict, decode, encode, now
from .bridge import HCError, action_key
from . import identity, survey

DDL = """
CREATE TABLE IF NOT EXISTS worktrees (
  path TEXT PRIMARY KEY, todo_id TEXT NOT NULL REFERENCES todos(id),
  repo TEXT NOT NULL, branch TEXT NOT NULL, base TEXT NOT NULL,
  state TEXT NOT NULL CHECK(state IN ('creating','owned','removing','removed','detached')),
  action_id TEXT NOT NULL, evidence TEXT, updated REAL NOT NULL
);
"""
PLAN_FIELDS = ("id","goal","acceptance","authority","priority","project","spec_ref","depends_on","addresses")
TERMINAL = ("completed","cancelled")
NAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]{0,63}")
SHA = re.compile(r"[0-9a-f]{40}")
MAX_RECOVERY_LAUNCHES = 2


# ---------------------------------------------------------------- adoption

def _plan(plan):
    if not isinstance(plan,dict) or not isinstance(plan.get("survey_id"),str) or not isinstance(plan.get("todos"),list) or not plan["todos"]:
        raise Conflict("adoption plan requires survey_id and a nonempty todos list")
    ids=set();addresses=set()
    for item in plan["todos"]:
        if not isinstance(item,dict) or set(PLAN_FIELDS)-set(item) or set(item)-set(PLAN_FIELDS)-{"auto"}:
            raise Conflict("each planned Todo states exactly: "+", ".join(PLAN_FIELDS)+" (optional auto)")
        strings=all(isinstance(item[k],str) for k in ("id","goal","acceptance","project","spec_ref"))
        lists=all(isinstance(item[k],list) and all(isinstance(v,str) and v for v in item[k]) for k in ("authority","depends_on","addresses"))
        if (not strings or not item["id"] or not lists or not item["addresses"] or type(item["priority"]) is not int
                or type(item.get("auto",False)) is not bool):
            raise Conflict("invalid planned Todo: "+str(item.get("id")))
        if item["id"] in ids or addresses.intersection(item["addresses"]) or len(set(item["addresses"]))!=len(item["addresses"]):
            raise Conflict("each Todo and address appears once in a plan")
        ids.add(item["id"]);addresses.update(item["addresses"])
    # Batch-internal dependencies are created before their dependents.
    pending=list(plan["todos"]);ordered=[];placed=set()
    while pending:
        ready=[i for i in pending if all(d not in ids or d in placed for d in i["depends_on"])]
        if not ready:raise Conflict("cyclic Todo dependency in plan")
        for i in ready:ordered.append(i);placed.add(i["id"]);pending.remove(i)
    return ordered


def _create_todo(s,item):
    args=(item["id"],item["goal"],item["acceptance"],item["authority"],item["priority"],item.get("auto",False),
          item["project"],item["spec_ref"],item["depends_on"])
    return s._create_todo(*args)


def _same_todo(s,item):
    t=s.todo(item["id"])
    want=(item["goal"],item["acceptance"],sorted(item["authority"]),item["priority"],item["project"],item["spec_ref"],
          list(dict.fromkeys(item["depends_on"])),"auto" if item.get("auto") else "manual")
    have=(t["goal"],t["acceptance"],sorted(t["authority"]),t["priority"],t["project"],t["spec_ref"],t["depends_on"],t["mode"])
    if t["status"] in TERMINAL or want!=have:
        raise Conflict("Todo "+item["id"]+" already exists with a different definition")


def adopt_batch(s,h,plan):
    """Adopt surveyed sessions under an explicit user plan: all or nothing in Store, labels afterwards."""
    items=_plan(plan)
    data=survey.load(s)
    if not data or plan["survey_id"]!=data["survey_id"]:raise Conflict("plan does not belong to the current survey")
    rows={r["address"]:r for r in data["sessions"]}
    p=s.profile();chief=(p["binding"] or {}).get("address")
    checked=[]
    for item in items:
        for address in item["addresses"]:
            row=rows.get(address)
            if not row or not row.get("identity"):raise Conflict(address+": not an identified session in the current survey")
            if address in (chief,os.environ.get("HC_TERMINAL_ID")):raise Conflict(address+": the Chief controller cannot be adopted")
            try:
                t=h.checked(row["identity"]);b=h.identify(address,t)
            except (HCError,Conflict) as e:
                raise Conflict(address+": surveyed identity is stale or unreachable: "+str(e))
            cwd=(t.get("foreground") or {}).get("cwd") or t.get("cwd") or ""
            if cwd!=row["worktree"]:raise Conflict(address+": worktree changed since the survey")
            labels=t.get("labels") or {}
            if labels.get("chief.role")=="controller":raise Conflict(address+": terminal is a Chief controller")
            if labels.get("chief.profile") not in (None,"",p["id"]):raise Conflict(address+": terminal belongs to another Chief")
            bound=s.row("SELECT todo_id FROM workers WHERE address=?",(b["address"],))
            other=labels.get("chief.todo")
            if (bound and bound["todo_id"]!=item["id"]) or (other not in (None,"",item["id"]) and
                    (s.row("SELECT status FROM todos WHERE id=?",(other,)) or {}).get("status") not in TERMINAL):
                raise Conflict(address+": Worker belongs to another Todo")
            checked.append((item,b,cwd))
    with survey.locked(s),s.tx():
        current=survey.load(s)
        if not current or current["survey_id"]!=data["survey_id"]:
            raise Conflict("survey replaced during adoption; refresh the plan")
        for item in items:
            if s.row("SELECT id FROM todos WHERE id=?",(item["id"],)):_same_todo(s,item)
            else:_create_todo(s,item)
        changed={b["address"]:s._bind(item["id"],b,cwd) for item,b,cwd in checked}
        for item,b,cwd in checked:
            s._event("adopt:"+action_key(item["id"],0,"bind",b,{}),item["id"],"worker.adopted",
                     {"address":b["address"],"survey_id":data["survey_id"],"worktree":cwd})
    result=[]
    for item,b,cwd in checked:
        wid=s.row("SELECT worker_id FROM workers WHERE address=?",(b["address"],))["worker_id"]
        entry={"todo":item["id"],"address":b["address"],"worker_id":wid,"worktree":cwd,"bound":"bound" if changed[b["address"]] else "unchanged"}
        m={"member_id":wid,"role":"worker","todo_id":item["id"]}
        try:
            t=h.checked(b)
            if identity.labels_match(t.get("labels") or {},p["id"],m):entry["label"]="unchanged"
            else:
                identity.tag(h,s,m,b,t)
                entry["label"]="applied"
        except (HCError,Conflict) as e:
            entry["label"]="failed: "+str(e)
            s.event("adopt-label:"+wid+":"+b["address"],item["id"],"worker.label_failed",{"address":b["address"],"error":str(e)})
        result.append(entry)
    return {"survey_id":data["survey_id"],"workers":result,"partial":any(e["label"].startswith("failed") for e in result)}


# ---------------------------------------------------------------- worktrees

def git(cwd,*args):
    env={k:v for k,v in os.environ.items() if k not in ("GIT_DIR","GIT_WORK_TREE","GIT_INDEX_FILE")}
    return subprocess.run(["git","-C",str(cwd),*args],capture_output=True,text=True,timeout=60,
                          env={**env,"GIT_TERMINAL_PROMPT":"0","GIT_OPTIONAL_LOCKS":"0"})


def _read(cwd,*args):
    p=git(cwd,*args)
    return p.stdout.strip() if p.returncode==0 else None


def _common(cwd):
    d=_read(cwd,"rev-parse","--path-format=absolute","--git-common-dir")
    return str(Path(d).resolve()) if d else None


def checkout_facts(repo,path):
    """Actual facts of path as a checkout of repo, or None when path is not one."""
    if not Path(path).is_dir() or _read(path,"rev-parse","--show-toplevel")!=str(path) or _common(path)!=_common(repo):
        return None
    return {"path":str(path),"head":_read(path,"rev-parse","HEAD"),"branch":_read(path,"branch","--show-current")}


def _branch_exists(repo,branch):
    return _read(repo,"rev-parse","--verify","--quiet","refs/heads/"+branch) is not None


def _listed(repo,path):
    return ("worktree "+str(path)) in (_read(repo,"worktree","list","--porcelain") or "").splitlines()


def worktrees(s,todo_id=None):
    q="SELECT * FROM worktrees"+(" WHERE todo_id=?" if todo_id else "")+" ORDER BY updated"
    return s.rows(q,(todo_id,) if todo_id else ())


def _admit(s,key,todo_id,target,intent,authorization,generation,revision,wake):
    """Record the in-flight effect in the existing action ledger before touching Git."""
    if generation is not None:
        # Automatic Chief: the Todo's authority must name 'worktree'.
        s.prepare_action(generation,todo_id,revision,key,"worktree",target,intent,wake)
        s.begin_action(key,generation)
        return
    if not isinstance(authorization,str) or not authorization.strip():
        raise Conflict("worktree effects need explicit user authorization or an authorized Chief generation")
    with s.tx():
        t=s.todo(todo_id)
        if t["status"] in TERMINAL and intent["op"]=="create":raise Conflict("Todo has ended")
        if s.row("SELECT id FROM actions WHERE todo_id=? AND state='unknown' AND id<>? LIMIT 1",(todo_id,key)):
            raise Conflict("reconcile unresolved effects on this Todo first")
        prev=s.row("SELECT state FROM actions WHERE id=?",(key,))
        if prev and prev["state"] not in ("absent","cancelled"):raise Conflict("action already recorded: "+prev["state"])
        stamped=encode({**intent,"authorization":authorization})
        if prev:
            s.db.execute("UPDATE actions SET state='unknown',intent=?,receipt=NULL,generation=?,revision=?,updated=? WHERE id=?",
                         (stamped,s.profile()["generation"],t["revision"],now(),key))
        else:
            s.db.execute("INSERT INTO actions(id,todo_id,generation,revision,kind,target,intent,state,updated,sender,created)"
                         " VALUES(?,?,?,?,'worktree',?,?,'unknown',?,'human',?)",
                         (key,todo_id,s.profile()["generation"],t["revision"],encode(target),stamped,now(),now()))


def _settle(s,key,state,receipt,path,worktree_state):
    with s.tx(allow_frozen=True):
        s.db.execute("UPDATE actions SET state=?,receipt=?,updated=? WHERE id=? AND state='unknown'",(state,encode(receipt),now(),key))
        if worktree_state is None:s.db.execute("DELETE FROM worktrees WHERE path=? AND action_id=?",(str(path),key))
        else:s.db.execute("UPDATE worktrees SET state=?,evidence=?,updated=? WHERE path=?",(worktree_state,encode(receipt),now(),str(path)))
    return s.row("SELECT * FROM worktrees WHERE path=?",(str(path),))


def create_worktree(s,todo_id,repo,commit,name,*,authorization=None,generation=None,revision=None,wake=None):
    """Create <profile>/worktrees/<name> on new branch chief/<name> at an exact commit."""
    if not NAME.fullmatch(name or ""):raise Conflict("worktree name must be a simple directory name")
    if not SHA.fullmatch(commit or ""):raise Conflict("worktree base must be an exact 40-hex commit id")
    if not Path(repo).is_absolute():raise Conflict("repo must be an explicit absolute path")
    top=_read(repo,"rev-parse","--show-toplevel")
    if not top or top!=str(Path(repo).resolve()):raise Conflict("repo must be the top level of a Git checkout")
    if _read(top,"rev-parse","--verify","--quiet",commit+"^{commit}")!=commit:raise Conflict("commit does not exist in repo")
    path=s.root/"worktrees"/name;branch="chief/"+name
    if path.parent.is_symlink() or path.parent.resolve()!=path.parent:
        raise Conflict("managed worktree parent is not the private profile directory")
    target={"repo":top,"path":str(path)};intent={"op":"create","commit":commit,"branch":branch}
    key=action_key(todo_id,0,"worktree",target,intent)
    row=s.row("SELECT * FROM worktrees WHERE path=?",(str(path),))
    if row and row["state"]=="owned" and (row["todo_id"],row["repo"],row["base"],row["branch"])==(todo_id,top,commit,branch):
        return row
    if row and row["state"]=="creating":
        # An interrupted creation: settle it from actual Git facts, never by retrying blindly.
        if row["action_id"]!=key:raise Conflict("another creation of this path is unresolved")
        facts=checkout_facts(top,path)
        if facts and facts["head"]==commit and facts["branch"]==branch:
            return _settle(s,key,"confirmed",{**facts,"recovered":True},path,"owned")
        if path.exists() or _branch_exists(top,branch):raise Conflict("interrupted creation left partial state; inspect "+str(path))
        _settle(s,key,"absent",{"evidence":"no checkout or branch after interruption"},path,None)
    elif row and row["state"]!="removed":
        raise Conflict("path is already managed as "+row["state"])
    if path.exists() or os.path.lexists(path):raise Conflict("path exists and is not a managed worktree")
    if _branch_exists(top,branch):raise Conflict("branch "+branch+" already exists; choose another name")
    _admit(s,key,todo_id,target,intent,authorization,generation,revision,wake)
    with s.tx():
        s.db.execute("INSERT OR REPLACE INTO worktrees(path,todo_id,repo,branch,base,state,action_id,updated) VALUES(?,?,?,?,?,'creating',?,?)",
                     (str(path),todo_id,top,branch,commit,key,now()))
    path.parent.mkdir(mode=0o700,exist_ok=True)
    p=git(top,"worktree","add","-b",branch,str(path),commit)
    facts=checkout_facts(top,path)
    if facts and facts["head"]==commit and facts["branch"]==branch:
        return _settle(s,key,"confirmed",facts,path,"owned")
    if not path.exists() and not _branch_exists(top,branch):
        _settle(s,key,"absent",{"error":p.stderr.strip()[-500:]},path,None)
        raise Conflict("worktree not created: "+p.stderr.strip()[-300:])
    raise Conflict("worktree creation "+key+" is uncertain; inspect "+str(path)+" before retrying")


def _inside(cwd,path):
    return bool(cwd) and (cwd==str(path) or cwd.startswith(str(path)+"/"))


def _live_in(h,path,machine="*"):
    """Addresses of live terminals (on machine; "*" = every machine) whose cwd is inside path. hc errors propagate: unverifiable is not empty."""
    found=[]
    for r in h.call("ls","--json")["terminals"]:
        if r.get("state")!="live" or machine!="*" and identity.machine_of(r["address"])!=machine:continue
        t=h.read(r["address"])
        if t.get("state")=="live" and any(_inside(c,path) for c in ((t.get("foreground") or {}).get("cwd"),t.get("cwd"))):
            found.append(r["address"])
    return found


def cleanup_worktree(s,h,path,ref,*,authorization=None,generation=None,revision=None,wake=None):
    """Remove an owned, clean worktree whose HEAD is integrated into ref. Keeps the branch; never forces."""
    path=Path(path)
    row=s.row("SELECT * FROM worktrees WHERE path=?",(str(path),))
    if not row or row["state"] not in ("owned","removing"):raise Conflict("not an owned managed worktree")
    top=row["repo"]
    if row["state"]=="removing":
        if not path.exists() and not _listed(top,path):
            return _settle(s,row["action_id"],"confirmed",{"removed":str(path),"recovered":True,"branch_kept":_branch_exists(top,row["branch"])},path,"removed")
        if not (path.exists() and _listed(top,path)):raise Conflict("interrupted removal left partial state; inspect "+str(path))
        _settle(s,row["action_id"],"absent",{"evidence":"checkout still present after interruption"},path,"owned")
    for w in s.workers():
        if _inside(w["worktree"],path):raise Conflict("Worker "+w["worker_id"]+" is still bound to this worktree; release it first")
    # Any live terminal in the path blocks removal, bound or not; unverifiable means refuse.
    try:occupants=_live_in(h,path)
    except (HCError,KeyError,TypeError) as e:
        raise Conflict("cannot verify that no live terminal uses this worktree: "+str(e))
    if occupants:raise Conflict("live terminal "+occupants[0]+" is in this worktree")
    if s.row("SELECT id FROM actions WHERE todo_id=? AND state IN ('prepared','unknown') LIMIT 1",(row["todo_id"],)):
        raise Conflict("reconcile unresolved effects on this Todo first")
    facts=checkout_facts(top,path)
    if not facts or not facts["head"] or facts["branch"]!=row["branch"]:
        raise Conflict("worktree is missing or its owned checkout identity changed")
    status=_read(path,"status","--porcelain=v1","--untracked-files=all")
    if status is None or status:raise Conflict("worktree has uncommitted or untracked changes")
    ref_commit=_read(top,"rev-parse","--verify","--quiet",ref+"^{commit}")
    if not ref_commit:raise Conflict("integration ref does not resolve to a commit")
    if git(top,"merge-base","--is-ancestor",facts["head"],ref_commit).returncode!=0:
        raise Conflict("worktree HEAD "+facts["head"]+" is not integrated into "+ref)
    target={"repo":top,"path":str(path)}
    intent={"op":"remove","head":facts["head"],"ref":ref,"ref_commit":ref_commit}
    key=action_key(row["todo_id"],0,"worktree",target,intent)
    _admit(s,key,row["todo_id"],target,intent,authorization,generation,revision,wake)
    with s.tx():
        s.db.execute("UPDATE worktrees SET state='removing',action_id=?,updated=? WHERE path=?",(key,now(),str(path)))
    p=git(top,"worktree","remove",str(path))
    if not path.exists() and not _listed(top,path):
        return _settle(s,key,"confirmed",{**intent,"removed":str(path),"branch_kept":_branch_exists(top,row["branch"])},path,"removed")
    if path.exists() and _listed(top,path):
        _settle(s,key,"absent",{"error":p.stderr.strip()[-500:]},path,"owned")
        raise Conflict("worktree not removed: "+p.stderr.strip()[-300:])
    raise Conflict("worktree removal "+key+" is uncertain; inspect "+str(path))


# ---------------------------------------------------------------- recovery

def recovery_plan(s,h,worker_id,profile):
    """Read-only: classify a Worker from hc facts and return grounded next steps. Never kills or relaunches."""
    w=s.row("SELECT * FROM workers WHERE worker_id=?",(worker_id,))
    if not w:raise Conflict("unknown Worker")
    b=decode(w["binding"])
    t=s.todo(w["todo_id"]);argv=s.launch_profile(profile)
    machine=identity.machine_of(w["address"]);cwd=w["worktree"]
    plan={"worker_id":worker_id,"todo_id":t["id"],"address":w["address"],"native_session":w["native_session"],
          "worktree":cwd,"diagnosis":None,"observed":None,"steps":[],"launch":None}
    if w["route_state"]!="bound":
        plan["diagnosis"]="detached";plan["steps"].append("Verify the migrated Worker route before recovery.");return plan
    try:
        if h.core(b["address"])!=b["core"]:
            plan["diagnosis"]="identity_changed";plan["steps"].append("Originating hc core changed; reconcile identity before relaunch.");return plan
        obs=h.observe(b)
        if obs.get("status")=="finished":
            term=h.read(b["address"])
            if term.get("created_ms")!=b["created_ms"] or term.get("pid")!=b["pid"]:
                plan["diagnosis"]="identity_changed";plan["steps"].append("Finished terminal identity differs; reconcile before relaunch.");return plan
    except HCError as e:
        plan.update(diagnosis="unreachable",observed={"error":str(e),"kind":e.kind})
        plan["steps"].append("hc cannot reach "+(machine or "the local server")+"; this is not evidence the Worker ended. Restore connectivity and re-run.")
        return plan
    plan["observed"]=obs;status=obs.get("status")
    if status=="identity_changed":
        plan["diagnosis"]="identity_changed"
        plan["steps"].append("A different process now answers at "+w["address"]+"; run identity reconciliation (chief-time tick) so hc-session continuity decides. Do not relaunch.")
        return plan
    if status not in ("finished","missing"):
        plan["diagnosis"]=status or "unknown"
        if status in ("blocked","error","unavailable"):
            plan["steps"].append("Inspect actual terminal/native failure; resolve the cause before retrying.")
        return plan
    plan["diagnosis"]=status
    if w["native_session"]:
        try:directory=h.session_directory(machine)
        except HCError:
            plan["steps"].append("hc-session unavailable; native session continuity not checked. Do not relaunch.")
            return plan
        elsewhere=[a for a,r in (directory or {}).items() if r.get("native_session")==w["native_session"] and a!=w["address"]]
        if elsewhere:
            plan["steps"].append("Native session continues at "+", ".join(sorted(elsewhere))+"; run identity reconciliation instead of relaunching.")
            return plan
    blockers=[]
    if t["status"] in TERMINAL:blockers.append("Todo has ended; release the binding: chief-time unbind "+shlex.join([t["id"],w["address"]]))
    if s.row("SELECT id FROM actions WHERE todo_id=? AND state IN ('prepared','unknown') LIMIT 1",(t["id"],)):
        blockers.append("Reconcile unresolved effects on this Todo (chief-time reconcile-action) before any relaunch.")
    if any(x["todo_id"]==t["id"] for x in s.pending_launches()):
        blockers.append("A confirmed launch is still being associated; do not launch again.")
    used=s.row("SELECT COUNT(*) AS n FROM actions WHERE todo_id=? AND kind='launch' AND state IN ('confirmed','unknown') AND intent LIKE ?",
               (t["id"],'%"intent_ref": "recover:%'))["n"]
    if used>=MAX_RECOVERY_LAUNCHES:blockers.append(f"{used} recovery launches already used for this Todo; ask the user instead of relaunching.")
    if "launch" not in t["authority"]:blockers.append("Todo does not authorize launch; ask the user.")
    try:facts=survey.repo_facts(h,w["address"],cwd) if cwd else None
    except (OSError,ValueError,HCError,subprocess.TimeoutExpired):facts=None
    if not facts or facts.get("root")!=cwd:blockers.append("Recorded worktree "+repr(cwd)+" is not a verified checkout; choose one explicitly.")
    # Without verified native session continuity, any live agent in the worktree may be this Worker resumed elsewhere.
    if cwd:
        try:occupants=_live_in(h,cwd,machine)
        except (HCError,KeyError,TypeError):occupants=["(hc listing unverifiable)"]
        if occupants:blockers.append("Live terminal "+", ".join(occupants)+" is in the recorded worktree; identify it (bind/reconcile) before any relaunch.")
    managed=s.row("SELECT state FROM worktrees WHERE path=?",(cwd,)) if s.row("SELECT name FROM sqlite_master WHERE name='worktrees'") else None
    if managed and managed["state"]!="owned":blockers.append("Managed worktree is "+managed["state"]+"; it cannot host a relaunch.")
    if blockers:
        plan["steps"]+=blockers;return plan
    ref="recover:"+worker_id+":"+action_key(t["id"],t["revision"],"route",b,{})[:12]
    plan["launch"]={"profile":profile,"argv":argv,"cwd":cwd,"machine":machine,"intent_ref":ref,"git":facts}
    plan["previous_binding"]=b
    plan["steps"]+=["Use recover-worker with the current Todo revision and claimed wake; keep the logical Worker binding."]
    return plan
