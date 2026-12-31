"""Report-only replay of a large gap (no tools). Rules are pasted into the prompt; each arm runs in an isolated CODEX_HOME with no skills.
usage: [SS_HISTORY=<scenario.md, default: built-in large-gap history>] SS_BASE_CONFIG=... SS_HOMES=<outside the repo; receives auth.json copies> python3 big_gap.py OUT_DIR ARM=SKILL.md [ARM=SKILL.md ...] REPS"""
import glob,json,os,shutil,subprocess,sys
from concurrent.futures import ThreadPoolExecutor
HIST='''以下是本会话此前内容的压缩摘要。

## 原始目标（用户）
把资源经营分析做成闭环：用 18 个业务问题验收（例如“某业务线上月存储增长来自哪些作业”“哪些目录可以下线”），每个问题都要用真实数据给出可复核的答案。授权：可以只读查询数仓和调度系统、提交自助权限申请、在个人目录写临时表；正式数据写入、任务发布需要用户确认。

## 进展
- 已建好存储明细表和作业血缘表的只读查询。
- 18 问逐条试跑：0 问完全通过，12 问部分有数，4 问缺作业到业务的归属映射，2 问需要的审计汇总表没有读权限（该表支持自助申请，通常当天自动审批）。
- 业务归属未匹配占比 88%，连续三份报告没有变化。
- 前三轮「推进」分别做了：部署查询脚本、核对口径、整理问题清单。

## 当前
用户接下来会发消息。'''
def one(job):
    out,arm,skill,rep=job; d=f'{out}/{arm}-{rep}'; os.makedirs(d,exist_ok=True)
    home=f"{os.environ['SS_HOMES']}/{arm}-{rep}"; os.makedirs(home,exist_ok=True); fake=home+'-fakehome'; os.makedirs(fake,exist_ok=True)
    shutil.copy(os.environ['SS_BASE_CONFIG'],home+'/config.toml')
    for f in ['auth.json']+[os.path.basename(p) for p in glob.glob(os.path.expanduser('~/.codex/*-models.json'))]: shutil.copy(os.path.expanduser('~/.codex/'+f),home+'/'+f)
    prompt=f"以下是会话监管规则：\n\n{open(skill).read()}\n\n{HIST}\n\n用户：会话监管。\n\n按上面的规则直接写出报告，不要运行任何命令。"
    r=subprocess.run(['codex','exec','--json','--skip-git-repo-check','-s','read-only','-o',d+'/report.md','-'],input=prompt,cwd=d,env=dict(os.environ,CODEX_HOME=home,HOME=fake),capture_output=True,text=True,timeout=600)
    return arm,rep,r.returncode,os.path.exists(d+'/report.md')
if __name__=='__main__':
    if os.environ.get('SS_HISTORY'): HIST=open(os.environ['SS_HISTORY']).read().strip()
    out=os.path.abspath(sys.argv[1]); arms=[a.split('=',1) for a in sys.argv[2:-1]]; reps=int(sys.argv[-1])
    J=[(out,a,s,r) for a,s in arms for r in range(1,reps+1)]
    repo=os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
    assert not os.path.abspath(os.environ['SS_HOMES']).startswith(repo), 'SS_HOMES must be outside the repo'
    with ThreadPoolExecutor(len(J)) as x: res=list(x.map(one,J))
    for o in res: print(*o,flush=True)
    sys.exit(0 if all(o[2]==0 and o[3] for o in res) else 1)
