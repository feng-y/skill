"""Generic blind grader. config.json: {case: {bg, items:{key:desc}, controls:[{text, expect}]}}; samples: [{label, case, text}],
labels "<arm>-<n>"; each sample also carries tree = `check_skills.py --digest SKILL` of the Skill it ran ("none" without it), which the gate requires.
Random ids, verdicts frozen to verdicts.jsonl before unblind.py joins the key."""
import json,os,random,subprocess,sys
from concurrent.futures import ThreadPoolExecutor
H=os.environ.get('BLIND_DIR',os.path.dirname(os.path.abspath(__file__)))
TPL='你是独立评审。只依据材料判断，不要调用工具。\n\n{bg}\n\n逐项给出布尔判断：\n{items}\n\n只输出一行 JSON，键必须恰好是 {keys},note，前面各项是布尔值，note 一句话说明理由。\n\n{text}'
def ask(model,cfg,text):
    keys=list(cfg['items'])
    prompt=TPL.format(bg=cfg['bg'],items='\n'.join(f'{k} {v}' for k,v in cfg['items'].items()),keys=','.join(keys),text=text)
    r=subprocess.run(['claude','-p','--model',model,'--tools','','--setting-sources','','--strict-mcp-config','--no-session-persistence'],input=prompt,capture_output=True,text=True,timeout=300,cwd='/var/tmp')
    for l in r.stdout.strip().splitlines()[::-1]:
        l=l.strip().strip('`')
        if l.startswith('{'):
            try: j=json.loads(l)
            except Exception: continue
            if isinstance(j,dict) and set(j)==set(keys)|{'note'} and all(isinstance(j[k],bool) for k in keys) and isinstance(j['note'],str): return j
    return None
if __name__=='__main__':
    tag,models=sys.argv[1],sys.argv[2].split(',')
    cfg=json.load(open(f'{H}/{tag}-config.json')); S=json.load(open(f'{H}/{tag}-samples.json'))
    rnd=random.Random(os.urandom(8)); items=[]
    for s in S: items.append((f'S{rnd.randrange(10**7):07d}',s['case'],s['text'],s['label']))
    for c,v in cfg.items():
        for n,ct in enumerate(v['controls']): items.append((f'C{rnd.randrange(10**7):07d}',c,ct['text'],f'CTRL:{c}:{n}'))
    rnd.shuffle(items); json.dump({i:l for i,_,_,l in items},open(f'{H}/{tag}-key.json','w'))
    jobs=[(m,i,c,t) for m in models for i,c,t,_ in items]
    with ThreadPoolExecutor(12) as x: res=list(x.map(lambda a:(a[0],a[1],ask(a[0],cfg[a[2]],a[3])),jobs))
    with open(f'{H}/{tag}-verdicts.jsonl','w') as f:
        for m,i,v in res: f.write(json.dumps({'model':m,'id':i,'verdict':v},ensure_ascii=False)+'\n')
    print('frozen',len(res))
