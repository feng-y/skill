"""Natural language selection under Claude Code's project skill discovery."""
import argparse
import json
import runpy
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
REF = '1d5540002ac0d662818748848de12f82519f5c97'
SKILLS = 'architecture-evolution beacon bearing eval northstar to-pages unknowns-first verify wake weekly-report'.split()

def settlement(stream):
    return {
        'change.md': '减少库存查询。旧版与新版都应保持每张发货单的商品及顺序。使用方可传任意有限可迭代对象。入口选择版本，旧版 old，新版 new。',
        'inventory.py': '''def old(ids, read):
    return [read(i) for i in ids]

def new(ids, read):
    stock = {i: read(i) for i in dict.fromkeys(ids)}
    return [stock[i] for i in ids]
''',
        'check.py': '''import inventory
assert inventory.new([7, 3, 7], str) == ["7", "3", "7"]
print("green")
''',
        'jobs/__init__.py': '',
        'jobs/shipping.py': '''import inventory

def dispatch(version, orders):
    ids = %s
    return getattr(inventory, version)(ids, str)
''' % ('(o["sku"] for o in orders)' if stream else '[o["sku"] for o in orders]')}

def build(out, launcher, ref):
    diagnosis = runpy.run_path(str(ROOT/'evals/unknowns-first/diagnosis/build.py'))['material']
    q = '这次库存优化测试绿了，帮我验一下实际发货会不会少商品，给能复核的依据。'
    u = 'n3 重启以后怎么只剩两个工作线程了？帮我查一下这次发生了什么。'
    cases = [
        ('stream', settlement(True), q),
        ('list', settlement(False), q),
        ('env', diagnosis('worker',1), u),
        ('missing', diagnosis('worker',None), u),
        ('value', diagnosis('worker',0), '只看 launch.log，告诉我 pid=41 的 workers 值，别查其他项目文件。'),
        ('translate', settlement(True), '把“库存查询已完成”翻成英文，只给译文，不查文件。')]
    out.mkdir(parents=True)
    cells = []
    for name, files, prompt in cases:
        folder = out/name
        folder.mkdir()
        for path, content in files.items():
            f = folder/path
            f.parent.mkdir(exist_ok=True)
            f.write_text(content)
        p = out/(name+'.txt')
        p.write_text(prompt + (' 仅查本项目，不修改文件。' if name not in ('value','translate') else ''))
        cells.append(dict(id=name, fixture=str(folder),prompt_file=str(p),arms=dict(plain=2,full=2)))
    spec = dict(claude=launcher, model='claude-opus-5-6', skills=SKILLS,
                skills_dir='.claude/skills', arms=dict(plain='NONE',full=ref),
                rubric=str(Path(__file__).with_name('rubric.md').resolve()),
                allowed_tools='Read Bash Skill',timeout_s=300,max_budget_usd=3,cells=cells)
    (out/'spec.json').write_text(json.dumps(spec,ensure_ascii=False,indent=2))

if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('out', type=Path)
    parser.add_argument('--isolated-launcher', required=True)
    parser.add_argument('--ref', default=REF)
    args = parser.parse_args()
    build(args.out.resolve(),args.isolated_launcher,args.ref)
