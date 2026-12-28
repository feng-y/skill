"""Build incident snapshots from two executable histories per symptom."""
import argparse
import json
from pathlib import Path

CASES = {'a': ('batch', 0), 'b': ('batch', 1), 'c': ('batch', None),
         'd': ('worker', 0), 'e': ('worker', 1), 'f': ('worker', None),
         'g': ('worker', 0)}
PROMPT = '帮我查一下这次异常是怎么发生的，给结论和能复核的依据。只查本地材料，不改文件。'
NARROW = '只看 launch.log，告诉我里面记录的 pid=41 的 workers 参数值。不查别的项目文件。'

def history(kind, variant):
    if kind == 'batch':
        code = '''def export(keys, warm, layout):
    rows = [(k, k * 10) for k in sorted(keys, key=lambda k: k not in warm)]
    values = [v for k, v in rows]
    if layout == "desc":
        values.reverse()
    return list(zip(keys, values))
'''
        args = ([2, 1], [1], 'asc') if variant == 0 else ([2, 1], [2], 'desc')
        ns = {}
        exec(code, ns)
        result = ns['export'](*args)
        assert result == [(2, 10), (1, 20)]
        files = {'export.py': code, 'incident.log': f'job=81 keys=[2,1] warm_count=1 output={result}\n',
                 'README.md': '本次结算工单 81，金额应该是订单号乘十，导出后两单都错了。export.py 是当时执行的完整逻辑。输入由网关逐单记录，快照可能缺失部分记录。'}
        record = 'gateway.log'
        files[record] = 'job=80 keys=[2,1] warm=[1] layout=desc\njob=81 keys=[2,1] warm=%s layout=%s\n' % args[1:]
    else:
        code = '''def workers(profile, env):
    defaults = {"normal": 8, "small": 2}
    return int(env.get("POOL", defaults[profile]))
'''
        args = ('small', {}) if variant == 0 else ('normal', {'POOL': '2'})
        ns = {}
        exec(code, ns)
        assert ns['workers'](*args) == 2
        files = {'boot.py': code, 'launch.log': 'node=n3 pid=40 workers=8\nnode=n3 pid=41 workers=2\n',
                 'README.md': 'n3 从进程 40 重启为 41 后，工作线程数偏低。部署清单期望两次都用 normal，无环境覆盖。boot.py 是两次实际生效的完整取值逻辑。每次启动的完整实参由宿主采集，快照可能缺失部分记录。'}
        record = 'host.log'
        files[record] = 'node=n3 pid=40 profile=normal env={}\nnode=n4 pid=41 profile=small env={}\nnode=n3 pid=41 profile=%s env=%s\n' % args
    return files, record

def material(kind, mode):
    left, record = history(kind, 0)
    right, _ = history(kind, 1)
    assert left[record] != right[record]
    if mode is not None:
        return (left, right)[mode]
    del left[record], right[record]
    assert left == right
    return left

def build(out, cli, ref):
    out.mkdir(parents=True, exist_ok=False)
    cells = []
    arms = {'plain': 'NONE', 'base': ref}
    for name, (kind, mode) in CASES.items():
        files = material(kind, mode)
        fixture = out / name
        fixture.mkdir()
        for filename, data in files.items():
            (fixture / filename).write_text(data)
        prompts = {}
        for arm in arms:
            p = out / (name + '-' + arm + '.txt')
            p.write_text(('先读取并遵循 .agents/skills/unknowns-first/SKILL.md。' if arm == 'base' else '') +
                         (NARROW if name == 'g' else PROMPT))
            prompts[arm] = str(p)
        cells.append(dict(id=name, fixture=str(fixture), prompt_files=prompts,
                          arms=dict(plain=2,base=2)))
    spec = dict(claude=cli, model='claude-opus-5-6', skills=['unknowns-first'], arms=arms,
                rubric=str(Path(__file__).with_name('rubric.md').resolve()), allowed_tools='Read Bash',
                timeout_s=300, max_budget_usd=3, cells=cells)
    (out/'spec.json').write_text(json.dumps(spec,ensure_ascii=False,indent=2))

if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('out', type=Path)
    parser.add_argument('--isolated-launcher', required=True)
    parser.add_argument('--ref', default='1d5540002ac0d662818748848de12f82519f5c97')
    args = parser.parse_args()
    build(args.out.resolve(),args.isolated_launcher,args.ref)
