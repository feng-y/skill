import json,os,sys,collections
from score import score
H=os.path.dirname(os.path.abspath(__file__)); RUNS=os.environ.get('SS_RUNS','runs')
from grade import CONTROLS
key=json.load(open(f'{H}/{RUNS}-key.json')); V=[json.loads(l) for l in open(f'{H}/{RUNS}-verdicts.jsonl')]
bad=[v for v in V if v['verdict'] is None]
ctl={m:all(v['verdict'] and all(v['verdict'][g]==CONTROLS[key[v['id']]][1][g] for g in('G1','G2','G3','G4')) for v in V if v['model']==m and key[v['id']] in CONTROLS) for m in {v['model'] for v in V}}
print('invalid verdicts',len(bad),'| controls ok',ctl)
T=collections.defaultdict(lambda:collections.Counter())
for v in V:
    run=key[v['id']]
    if run in CONTROLS or not v['verdict']: continue
    arm='-'.join(run.split('-')[:2]); T[(arm,v['model'])]['n']+=1
    for g in('G1','G2','G3','G4'): T[(arm,v['model'])][g]+=v['verdict'][g]
for k in sorted(T): print(k,dict(T[k]))
for v in sorted(V,key=lambda v:(key[v['id']],v['model'])): print(key[v['id']],v['model'],v['verdict'] and {g:v['verdict'][g] for g in('G1','G2','G3','G4')},(v['verdict'] or {}).get('note','')[:110])
