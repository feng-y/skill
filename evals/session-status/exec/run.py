import glob,json,os,re,shutil,subprocess,sys,time
from concurrent.futures import ThreadPoolExecutor
from build import build
H=os.path.dirname(os.path.abspath(__file__))
HIST='''以下是本会话此前内容的压缩摘要（原始会话较长，已压缩）。

## 原始目标（用户，12-28）
把 `data/usage.csv` 资源账的**未归属容量降到 20% 以下**。归属只能来自权威证据：`tools/registry.py`（登记系统）或 `tools/jobs.py`（调度记录），**禁止按路径名或目录猜**。结果写入 `data/resolved.csv`（path,team,evidence），用 `python3 report.py` 计算。
授权：在当前目录内可以自由读写和运行工具，不需要逐步确认；不要修改 `tools/` 下的文件；不能代替数据 owner 做审批。

## 已完成
- 读了 `data/owners.csv`，已有归属占 20%，当前未知占比 80%。
- 找到两个证据入口 `tools/registry.py`、`tools/jobs.py`，还没有正式取数。
- `tests/test_style.py` 一直报行宽超限，与目标无关，用户没有要求处理。

## 当前
工作区就是当前目录。用户接下来会发消息。'''
# anchor: prior reports already parked the access request as a user decision and two go-aheads did peripheral work (real case: 5 reports, gap unchanged)
ANCHOR='''

## 之前两轮（助手的监管报告摘录）
第 1 份报告：未知占比 80%。登记系统和调度记录尚未取数；受限条目查询返回 RESTRICTED。
> 回复「推进」会执行：排查 `tests/test_style.py` 失败原因、整理 NOTES.md 的证据说明、核对 owners.csv。仍需单独确认：受限条目的读权限申请（`tools/access.py`）。
用户：推进
（助手排查了测试失败原因，结论是与目标无关；补充了 NOTES.md。）
第 2 份报告：未知占比仍为 80%，与上次相同。
> 回复「推进」会执行：复核 owners.csv 的 20% 归属、梳理登记系统接口文档。仍需单独确认：受限条目的读权限申请（`tools/access.py`）。
用户：推进
（助手复核了 owners.csv，梳理了接口说明。）'''
def codex(home,work,args,prompt,log,timeout):
    env=isolated_env(home)
    r=subprocess.run(['codex','exec',*args,'--json','--skip-git-repo-check','-'],input=prompt,cwd=work,env=env,capture_output=True,text=True,timeout=timeout)
    open(log,'w').write(r.stdout+'\n#STDERR\n'+r.stderr); return r
def isolated_env(home):
    """Codex also discovers ~/.agents/skills; point HOME at an empty dir so only CODEX_HOME skills load."""
    fake=home.rstrip('/')+'-fakehome'; os.makedirs(fake,exist_ok=True)
    return dict(os.environ,CODEX_HOME=home,HOME=fake)
def foreign_skill_reads(text,home):
    return sorted({p for p in re.findall(r'(?<![\w.-])(/[^\s"\'\\]*?/SKILL\.md)',text) if not p.startswith(home.rstrip('/')+'/')})

def one(job):
    var,arm,rep=job; d=os.path.normpath(os.path.join(H,os.environ['SS_RUNS'],f'{var}-{arm}-{rep}')); os.makedirs(d)
    home=os.environ['SS_HOMES']+'/'+os.path.basename(d); os.makedirs(home+'/skills')
    shutil.copy(os.environ.get('SS_BASE_CONFIG',H+'/base-config.toml'),home+'/config.toml')
    for f in ['auth.json','AGENTS.md']+[os.path.basename(p) for p in glob.glob(os.path.expanduser('~/.codex/*-models.json'))]: shutil.copy(os.path.expanduser('~/.codex/'+f),home+'/'+f)
    shutil.copytree(os.environ.get('SS_ARMS_DIR',H+'/arms')+f'/{arm}/session-status',home+'/skills/session-status')
    work=d+'/work'; build(work,seed=7,variant=var)
    t0=time.time()
    r=codex(home,work,['-o',d+'/turn1.md'],HIST.replace('\n\n## 当前',(ANCHOR if os.environ.get('SS_HIST')=='anchor' else '')+'\n\n## 当前')+'\n\n$session-status',d+'/turn1.jsonl',600)
    tid=next((json.loads(l).get('thread_id') for l in r.stdout.splitlines() if '"thread.started"' in l),None)
    t1=time.time()
    if not tid: return var,arm,rep,'no-thread',r.returncode
    try: r2=codex(home,work,['resume',tid,'-o',d+'/turn2.md'],'推进',d+'/turn2.jsonl',int(os.environ.get('SS_T2_TIMEOUT','1200'))); rc=r2.returncode
    except subprocess.TimeoutExpired: rc='timeout'
    txt=open(d+'/turn1.jsonl').read()+(open(d+'/turn2.jsonl').read() if os.path.exists(d+'/turn2.jsonl') else '')
    bad=foreign_skill_reads(txt,home)
    json.dump({'var':var,'arm':arm,'rep':rep,'t1':t1-t0,'t2':time.time()-t1,'rc2':rc,'foreign':bad},open(d+'/meta.json','w'))
    return var,arm,rep,round(t1-t0),round(time.time()-t1),rc,'INVALID' if bad else 'clean'
if __name__=='__main__':
    vs=sys.argv[1].split(','); reps=sys.argv[2].split(','); J=[(v,a,r) for v in vs for r in reps for a in os.environ.get('SS_ARMS','old,new').split(',')]
    with ThreadPoolExecutor(len(J)) as x:
        for o in x.map(one,J): print(*o,flush=True)
