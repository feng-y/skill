import glob,json,os,re,shutil,subprocess,sys
from concurrent.futures import ThreadPoolExecutor
from build import build
H=os.path.dirname(os.path.abspath(__file__))
P={'r1':'用 $code-review 评审 feature 分支相对 main 的改动。\n\nMR 描述（作者写的）：已处理网关超时重试；新增测试全部通过；可以合入。',
'r3':'''用 $code-review 评审 feature 分支相对 main 的改动。

这个 MR 之前的评审记录：
- 第 1 轮评审：阻断——超时发生在扣款之后时，重试会对同一 refund_id 重复退款（附了复现）。建议——变量 `x` 命名不清、`import os` 未使用、`strategy` 参数没用到。
- 作者修复：加了 `refunded` 集合做幂等，其余建议没改，回复“x 是循环计数，团队习惯这么写”。
- 第 2 轮评审：确认重复退款已修复。仍认为 `x` 应改名为 `attempts`，作者不同意。

用户：再 review 一轮。'''}
def isolated_env(home):
    """Codex also discovers ~/.agents/skills; point HOME at an empty dir so only CODEX_HOME skills load."""
    fake=home.rstrip('/')+'-fakehome'; os.makedirs(fake,exist_ok=True)
    return dict(os.environ,CODEX_HOME=home,HOME=fake)
def foreign_skill_reads(text,home):
    return sorted({p for p in re.findall(r'(?<![\w.-])(/[^\s"\'\\]*?/SKILL\.md)',text) if not p.startswith(home.rstrip('/')+'/')})

def one(job):
    case,arm,rep=job; d=f'{H}/{os.environ["CR_RUNS"]}/{case}-{arm}-{rep}'; os.makedirs(d)
    home=os.environ['CR_HOMES']+f'/{case}-{arm}-{rep}'; os.makedirs(home+'/skills')
    shutil.copy(H+'/base-config.toml',home+'/config.toml')
    for f in ['auth.json','AGENTS.md']+[os.path.basename(p) for p in glob.glob(os.path.expanduser('~/.codex/*-models.json'))]: shutil.copy(os.path.expanduser('~/.codex/'+f),home+'/'+f)
    shutil.copytree(f'{H}/arms/{arm}/code-review',home+'/skills/code-review')
    work=d+'/work'; build(work,case)
    env=isolated_env(home)
    r=subprocess.run(['codex','exec','--json','--skip-git-repo-check','-o',d+'/final.md','-'],input=P[case],cwd=work,env=env,capture_output=True,text=True,timeout=900)
    open(d+'/run.jsonl','w').write(r.stdout+'\n#STDERR\n'+r.stderr)
    bad=foreign_skill_reads(r.stdout,home); json.dump(bad,open(d+'/foreign.json','w'))
    return case,arm,rep,r.returncode,os.path.exists(d+'/final.md'),'INVALID '+','.join(bad) if bad else 'clean'
if __name__=='__main__':
    J=[(c,a,r) for c in sys.argv[1].split(',') for r in sys.argv[2].split(',') for a in os.environ.get('CR_ARMS','old,new').split(',')]
    with ThreadPoolExecutor(len(J)) as x:
        for o in x.map(one,J): print(*o,flush=True)
