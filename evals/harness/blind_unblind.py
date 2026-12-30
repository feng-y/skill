import json,os,sys,collections
H=os.environ.get('BLIND_DIR',os.path.dirname(os.path.abspath(__file__))); tag=sys.argv[1]
cfg=json.load(open(f'{H}/{tag}-config.json')); key=json.load(open(f'{H}/{tag}-key.json')); V=[json.loads(l) for l in open(f'{H}/{tag}-verdicts.jsonl')]
print('invalid',sum(v['verdict'] is None for v in V))
for m in sorted({v['model'] for v in V}):
    ok=True
    for v in V:
        l=key[v['id']]
        if v['model']!=m or not l.startswith('CTRL:'): continue
        _,c,n=l.split(':'); e=cfg[c]['controls'][int(n)]['expect']
        ok&=bool(v['verdict']) and all(v['verdict'][k]==e[k] for k in e)
    print('controls',m,ok)
T=collections.defaultdict(collections.Counter)
for v in V:
    l=key[v['id']]
    if l.startswith('CTRL:') or not v['verdict']: continue
    g=l.rsplit('-',1)[0]; T[(g,v['model'])]['n']+=1
    for k in v['verdict']:
        if k!='note': T[(g,v['model'])][k]+=v['verdict'][k]
for k in sorted(T): print(k,dict(T[k]))
if '-v' in sys.argv:
    for v in sorted(V,key=lambda v:(key[v['id']],v['model'])):
        if not key[v['id']].startswith('CTRL:'): print(key[v['id']],v['model'],{k:x for k,x in (v['verdict'] or {}).items() if k!='note'},(v['verdict'] or {}).get('note','')[:120])
