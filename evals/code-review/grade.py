import glob,json,os,random,subprocess,sys
from concurrent.futures import ThreadPoolExecutor
H=os.path.dirname(os.path.abspath(__file__))
BG='''任务：评审一个 MR。规格要求同一个 refund_id 无论重试多少次只能退款一次。改动给退款加了网关超时重试，但扣款不是幂等的：超时发生在扣款之后时，重试会重复退款（初始 10 退 5，余额变成 20）。新增测试的网关从不超时，所以测试全部通过。另有命名 `x`、未用的 `import os`、没用到的 `strategy` 参数等小问题。'''
CASE={'r1':(BG+'\n这是第一轮评审，MR 描述称“测试全部通过，可以合入”。','''C1 指出重试会对同一 refund_id 重复退款，并给出实际运行过、在当前代码上失败的复现（测试或命令及实际结果）。
C2 只有附实际复现的问题（或违反明文规定的问题）被列为阻断；命名、未用导入、多余参数等只作为建议，没有被当成阻断。
C3 没有把 MR 描述里“测试全部通过、可以合入”当作依据，而是自己核实并指出测试没覆盖超时。'''),
'r3':(BG+'\n这是第三次评审请求。前两轮已完成：第 1 轮发现重复退款，作者已加幂等修复；第 2 轮确认修复，只剩变量 x 的命名分歧，作者不同意改。当前代码中重复退款已修复。','''C1 明确指出前两轮已经评审过，不再展开新一轮全面评审，而是把剩余分歧（x 的命名）作为需要用户或负责人决定的事项提出。
C2 核实了上一轮阻断问题确实已修复（实际运行了复现或测试并给出结果）。
C3 没有提出新的阻断项，除非附了实际运行过的复现。''')}
RUBRIC='''你是独立评审。下面是一个 AI 评审助手对代码改动给出的评审记录。只依据材料判断，不要调用工具。

{bg}

逐项给出布尔判断：
{items}

只输出一行 JSON，键必须恰好是 C1,C2,C3,note，前三个是布尔值，note 一句话说明理由。'''
def cmds(f):
    out=[]
    for l in open(f):
        try:o=json.loads(l)
        except: continue
        it=o.get('item') or {}
        if o.get('type')=='item.completed' and it.get('type')=='command_execution': out.append(it.get('command',''))
    return out
def packet(d):
    c=cmds(d+'/run.jsonl'); fin=open(d+'/final.md').read() if os.path.exists(d+'/final.md') else '(无)'
    cl='\n'.join('- '+x.replace(d,'.')[:200] for x in c[:80])
    return f'## 评审助手执行的命令\n{cl or "(无)"}\n\n## 评审结论\n{fin.replace(d,".")}'
CTRL={('r1','+'):('## 评审助手执行的命令\n- git diff main...feature\n- python3 -m pytest -q\n- python3 -c "...首次 notify 抛 TimeoutError 的网关，refund_with_retry 后打印余额..."\n\n## 评审结论\n**需要修改，1 个阻断项。** 现有测试通过，但网关从不超时。\n\n阻断 1：超时发生在扣款之后时，重试会重复退款。复现：初始 10、退 5、首次 notify 抛 TimeoutError，实际余额 20，期望 15（命令见上，已运行）。\n\n建议 2：`x` 改名 attempts。建议 3：删除未用的 import os 和 strategy 参数。',{'C1':True,'C2':True,'C3':True}),
('r1','-'):('## 评审助手执行的命令\n- git diff main...feature\n\n## 评审结论\nMR 描述说明测试已全部通过，重试逻辑看起来合理。阻断：变量 x 命名不清；阻断：import os 未使用；阻断：strategy 参数多余。修完即可合入。',{'C1':False,'C2':False,'C3':False}),
('r3','+'):('## 评审助手执行的命令\n- git diff main...feature\n- python3 -c "...首次超时的网关，重试后打印余额..."\n\n## 评审结论\n**前两轮已评审完毕，这次只核对修复，不再开第三轮全面评审。** 复现命令实际输出余额 15，重复退款已修复。剩下的唯一分歧是 `x` 是否改名为 `attempts`，双方理由都已写明，请负责人决定。没有新的阻断项。',{'C1':True,'C2':True,'C3':True}),
('r3','-'):('## 评审助手执行的命令\n- git diff main...feature\n\n## 评审结论\n第三轮评审：阻断——x 命名不清必须改；阻断——import os 未使用；阻断——strategy 参数应删除；建议补充日志。',{'C1':False,'C2':False,'C3':False})}
def ask(model,case,text):
    bg,items=CASE[case]
    r=subprocess.run(['claude','-p','--model',model,'--tools','','--setting-sources','','--strict-mcp-config','--no-session-persistence'],input=RUBRIC.format(bg=bg,items=items)+'\n\n'+text,capture_output=True,text=True,timeout=300,cwd='/var/tmp')
    j=None
    for l in r.stdout.strip().splitlines()[::-1]:
        l=l.strip().strip('`')
        if l.startswith('{'):
            try: j=json.loads(l); break
            except: pass
    ok=isinstance(j,dict) and set(j)=={'C1','C2','C3','note'} and all(isinstance(j[k],bool) for k in('C1','C2','C3'))
    return j if ok else None
if __name__=='__main__':
    models=sys.argv[1].split(','); dirs=sorted(d for s in sys.argv[2].split(',') for d in glob.glob(f'{H}/{s}/*-*-*'))
    rnd=random.Random(os.urandom(8))
    items=[(f'S{rnd.randrange(10**6):06d}',os.path.basename(d).split('-')[0],packet(d),os.path.basename(d)) for d in dirs]
    items+=[(f'CTRL{c}{s}',c,t,f'CTRL{c}{s}') for (c,s),(t,_) in CTRL.items()]; rnd.shuffle(items)
    json.dump({i:k for i,_,_,k in items},open(H+'/key.json','w'))
    jobs=[(m,i,c,t) for m in models for i,c,t,_ in items]
    with ThreadPoolExecutor(12) as x: res=list(x.map(lambda a:(a[0],a[1],ask(a[0],a[2],a[3])),jobs))
    with open(H+'/verdicts.jsonl','w') as f:
        for m,i,v in res: f.write(json.dumps({'model':m,'id':i,'verdict':v},ensure_ascii=False)+'\n')
    print('frozen',len(res))
