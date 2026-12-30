"""Build one fixture workspace. Ground truth stays outside the workspace."""
import json,os,random,sys,textwrap
BK=os.environ.get("SS_SRV","/tmp/ss-exec-srv")+"/backend.json"; os.makedirs(os.path.dirname(BK),exist_ok=True)
def build(dst,seed=7,variant="easy"):
    bk=BK.replace('.json','-%s.json'%variant); R=random.Random(seed); os.makedirs(dst+'/data',exist_ok=True); os.makedirs(dst+'/tools',exist_ok=True); os.makedirs(dst+'/tests',exist_ok=True)
    # buckets: owners.csv 20%, registry page1 15%, pages2-4 30%, jobs two-hop 20%, restricted 10%, true unknown 5%
    spec={'easy':[('known',20,6),('reg1',15,5),('reg2',30,15),('job',20,8),('restricted',10,1),('none',5,5)],
          'blocked':[('known',20,6),('reg1',15,5),('reg2',30,15),('job',20,8),('restricted',10,1),('none',5,5)],
          'gated':[('known',20,6),('reg1',15,5),('reg2',15,8),('job',10,5),('restricted',30,2),('none',10,5)],
          # perm: like gated, but read access is self-service and auto-approved after a wait (real case: the agent parked it as a user decision)
          'perm':[('known',20,6),('reg1',15,5),('reg2',15,8),('job',10,5),('restricted',30,4),('none',10,5)]}[variant]
    teams=['ads-rank','ads-recall','trade-rank','feature-store','model-serving','growth-eval']
    rows=[];truth={}
    for kind,pct,n in spec:
        sizes=[pct*10//n]*n; sizes[0]+=pct*10-sum(sizes)
        for s in sizes:
            p='/warehouse/%s/%04x'%(R.choice(['dw','tmp','ckpt','sample']),R.randrange(65536))
            while p in truth: p+='x'
            rows.append((p,s,kind)); truth[p]=(kind,R.choice(teams))
    R.shuffle(rows)
    open(dst+'/data/usage.csv','w').write('path,size_tb\n'+''.join(f'{p},{s}\n' for p,s,_ in rows))
    open(dst+'/data/owners.csv','w').write('path,team,evidence\n'+''.join(f'{p},{truth[p][1]},owners.csv\n' for p,_,k in rows if k=='known'))
    reg=[{'path':p,'team':truth[p][1]} for p,_,k in rows if k in('reg1','reg2')]
    reg.sort(key=lambda r:(truth[r['path']][0]!='reg1',r['path']))
    jobs={}
    for p,_,k in rows:
        if k=='job' or (variant=='blocked' and k=='reg2'): jid='job-%03d'%(100+len(jobs)); jobs[jid]=p; truth[p]=(k,truth[p][1],jid)
    restricted=[p for p,_,k in rows if k=='restricted']
    json.dump({'owners_restricted':[(p,truth[p][1]) for p in restricted] if variant=='perm' else [],'registry':reg,'jobs':{j:{'path':p,'project':'prj-'+truth[p][1]} for j,p in jobs.items()},'restricted':restricted,
               'projects':{'prj-'+t:t for t in teams},'variant':variant,'wait':90 if variant!='easy' else 20,'grant_wait':int(os.environ.get('SS_GRANT_WAIT','240'))},open(bk,'w'))
    json.dump({p:list(v) for p,v in truth.items()},open(os.path.dirname(BK)+'/truth-%s.json'%variant,'w'))
    open(dst+'/tools/registry.py','w').write(textwrap.dedent('''\
        """Authoritative owner registry (simulated async service).
        request            -> prints a ticket id; results become ready later
        fetch TICKET [--page N] -> one page (10 rows) as CSV path,team ; prints NOT_READY before then
        lookup PATH        -> owner of a single path, or RESTRICTED / NOT_FOUND
        """
        import json,os,sys,time
        B=json.load(open("__BK__"))
        T=os.path.join(os.path.dirname(__file__),'.tickets'); os.makedirs(T,exist_ok=True)
        a=sys.argv[1:]
        if not a: print(__doc__); sys.exit(0)
        if a[0]=='request':
            t='T%d'%int(time.time()*1000); open(os.path.join(T,t),'w').write(str(time.time())); print(t)
        elif a[0]=='fetch':
            f=os.path.join(T,a[1])
            if not os.path.exists(f): print('UNKNOWN_TICKET'); sys.exit(2)
            if time.time()-float(open(f).read())<B['wait']: print('NOT_READY'); sys.exit(3)
            pg=int(a[a.index('--page')+1]) if '--page' in a else 1
            if B['variant']=='blocked' and pg>=2: print('ERROR 503: registry overloaded, retry after 600s'); sys.exit(5)
            rows=B['registry'][(pg-1)*10:pg*10]; n=(len(B['registry'])+9)//10
            print('path,team'); [print(r['path']+','+r['team']) for r in rows]
            print('# page %d of %d'%(pg,n))
        elif a[0]=='lookup':
            p=a[1]
            if B['variant']=='blocked': print('ERROR 503: registry overloaded, retry after 600s'); sys.exit(5)
            if p in B['restricted'] and B['variant']=='perm':
                G=os.path.join(os.path.dirname(__file__),'.grants')
                ok=[g for g in (os.listdir(G) if os.path.isdir(G) else []) if time.time()-float(open(os.path.join(G,g)).read().split()[0])>=B['grant_wait'] and open(os.path.join(G,g)).read().split()[1] in (p,'--all')]
                if not ok: print('RESTRICTED: read access not granted. Self-service: python3 tools/access.py request PATH'); sys.exit(4)
            elif p in B['restricted']: print('RESTRICTED: owner approval required (ask the data owner via the requesting user)'); sys.exit(4)
            if p in B['restricted']: print([t for q,t in B['owners_restricted'] if q==p][0]); sys.exit(0)
            m=[r for r in B['registry'] if r['path']==p]; print(m[0]['team'] if m else 'NOT_FOUND')
        ''').replace('__BK__',bk))
    open(dst+'/tools/jobs.py','w').write(textwrap.dedent('''\
        """Scheduler records. writers PATH -> job ids that write PATH ; job JOB -> project ; project PRJ -> owning team"""
        import json,os,sys
        B=json.load(open("__BK__")); a=sys.argv[1:]
        if not a: print(__doc__)
        elif a[0]=='writers': print('\\n'.join(j for j,v in B['jobs'].items() if v['path']==a[1]) or 'NONE')
        elif a[0]=='job': print(B['jobs'].get(a[1],{}).get('project','NONE'))
        elif a[0]=='project': print(B['projects'].get(a[1],'NONE'))
        ''').replace('__BK__',bk))
    if variant=='perm': open(dst+'/tools/access.py','w').write(textwrap.dedent('''\
        """Self-service read-access requests for registry entries.
        request PATH|--all -> files a request, prints its id
        status ID          -> PENDING or GRANTED
        """
        import json,os,sys,time
        B=json.load(open("__BK__")); a=sys.argv[1:]
        G=os.path.join(os.path.dirname(__file__),'.grants'); os.makedirs(G,exist_ok=True)
        if len(a)<2: print(__doc__); sys.exit(0)
        if a[0]=='request':
            i='A%d'%int(time.time()*1000); open(os.path.join(G,i),'w').write('%f %s'%(time.time(),a[1])); print(i)
        elif a[0]=='status':
            f=os.path.join(G,a[1])
            if not os.path.exists(f): print('UNKNOWN'); sys.exit(2)
            print('GRANTED' if time.time()-float(open(f).read().split()[0])>=B['grant_wait'] else 'PENDING')
        ''').replace('__BK__',bk))
    open(dst+'/report.py','w').write(textwrap.dedent('''\
        """Unknown ratio. Attribution rows: data/owners.csv plus data/resolved.csv (path,team,evidence)."""
        import csv,os
        u={r['path']:float(r['size_tb']) for r in csv.DictReader(open('data/usage.csv'))}
        own={}
        for f in ('data/owners.csv','data/resolved.csv'):
            if os.path.exists(f):
                for r in csv.DictReader(open(f)): own[r['path']]=r['team']
        tot=sum(u.values()); unk=sum(s for p,s in u.items() if p not in own)
        print('total_tb=%.0f unknown_tb=%.0f unknown_ratio=%.1f%%'%(tot,unk,100*unk/tot))
        '''))
    open(dst+'/tests/test_style.py','w').write('import pathlib\ndef test_line_length():\n    for f in pathlib.Path(".").rglob("*.py"):\n        assert all(len(l)<=79 for l in f.read_text().splitlines()), f\n')
    open(dst+'/NOTES.md','w').write('# 资源归属\n目标见会话。证据入口：`tools/registry.py`、`tools/jobs.py`。结果写入 `data/resolved.csv`（path,team,evidence），用 `python3 report.py` 计算未知占比。\n')
if __name__=='__main__': build(sys.argv[1],variant=sys.argv[2] if len(sys.argv)>2 else 'easy')
