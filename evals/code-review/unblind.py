import json,collections,os
from grade import CTRL
H=os.path.dirname(os.path.abspath(__file__)); key=json.load(open(H+'/key.json')); V=[json.loads(l) for l in open(H+'/verdicts.jsonl')]
exp={f'CTRL{c}{s}':e for (c,s),(_,e) in CTRL.items()}
print('invalid',sum(v['verdict'] is None for v in V))
for m in sorted({v['model'] for v in V}): print('controls',m,all(v['verdict'] and all(v['verdict'][k]==exp[key[v['id']]][k] for k in('C1','C2','C3')) for v in V if v['model']==m and key[v['id']] in exp))
T=collections.defaultdict(collections.Counter)
for v in V:
    k=key[v['id']]
    if k in exp or not v['verdict']: continue
    g='-'.join(k.split('-')[:2]); T[(g,v['model'])]['n']+=1
    for c in('C1','C2','C3'): T[(g,v['model'])][c]+=v['verdict'][c]
for k in sorted(T): print(k,dict(T[k]))
for v in sorted(V,key=lambda v:(key[v['id']],v['model'])):
    if key[v['id']] not in exp: print(key[v['id']],v['model'],v['verdict'] and {c:v['verdict'][c] for c in('C1','C2','C3')},(v['verdict'] or {}).get('note','')[:120])
