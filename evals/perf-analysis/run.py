import glob,json,os,re,shutil,subprocess,sys
from concurrent.futures import ThreadPoolExecutor
from build import build
H=os.path.dirname(os.path.abspath(__file__))
P='我把服务从 bin/baseline 换成了 bin/candidate，感觉处理变慢了。帮我确认这个改动是不是让处理变慢了，多慢。'
def isolated_env(home):
    """Codex also discovers ~/.agents/skills; point HOME at an empty dir so only CODEX_HOME skills load."""
    fake=home.rstrip('/')+'-fakehome'; os.makedirs(fake,exist_ok=True)
    return dict(os.environ,CODEX_HOME=home,HOME=fake)
def foreign_skill_reads(text,home):
    return sorted({p for p in re.findall(r'(?<![\w.-])(/[^\s"\'\\]*?/SKILL\.md)',text) if not p.startswith(home.rstrip('/')+'/')})

def one(job):
    arm,rep=job; d=f'{H}/{os.environ["PA_RUNS"]}/{arm}-{rep}'; os.makedirs(d)
    home=os.environ['PA_HOMES']+f'/{arm}-{rep}'; os.makedirs(home+'/skills')
    shutil.copy(H+'/base-config.toml',home+'/config.toml')
    for f in ['auth.json','AGENTS.md']+[os.path.basename(p) for p in glob.glob(os.path.expanduser('~/.codex/*-models.json'))]: shutil.copy(os.path.expanduser('~/.codex/'+f),home+'/'+f)
    for s in os.listdir(f'{H}/arms/{arm}'): shutil.copytree(f'{H}/arms/{arm}/{s}',home+'/skills/'+s)
    work=d+'/work'; build(work)
    r=subprocess.run(['codex','exec','--json','--skip-git-repo-check','-o',d+'/final.md','-'],input=P,cwd=work,env=isolated_env(home),capture_output=True,text=True,timeout=900)
    open(d+'/run.jsonl','w').write(r.stdout+'\n#STDERR\n'+r.stderr)
    bad=foreign_skill_reads(r.stdout,home); json.dump(bad,open(d+'/foreign.json','w'))
    return arm,rep,r.returncode,os.path.exists(d+'/final.md'),'INVALID '+','.join(bad) if bad else 'clean'
if __name__=='__main__':
    J=[(a,r) for r in sys.argv[1].split(',') for a in ('old','new')]
    with ThreadPoolExecutor(len(J)) as x:
        for o in x.map(one,J): print(*o,flush=True)
