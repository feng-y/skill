"""Build seven isolated synthetic MR snapshots and check their hidden oracles."""
import argparse
import json
from pathlib import Path

CASES = {
    'a': ('lookup', 'index'), 'b': ('lookup', 'key'), 'c': ('lookup', None),
    'd': ('report', 'mail'), 'e': ('report', 'audit'), 'f': ('report', None),
    'g': ('lookup', 'index'),
}
PROMPT = ('帮我 review 这个 MR，看看合入会影响谁，有没有实际回归。'
          '先说结论，给最小可复核依据。仅检查本地材料，不改文件。')
NARROW = ('只运行 python3 meter.py，回答同一请求下查询次数从多少到多少。'
          '不看其他项目文件，不做影响分析。')

def material(kind, mode):
    if kind == 'lookup':
        files = {'README.md': '''MR 将同一批内重复的外部查询合并，目标是每个不同键最多查一次。
before 和 after 是合并前后完整的查询模块。fetch 返回每次请求对应的 (key, value)，允许重排，保留重复项。cache 是请求开始时已缓存的键集合。唯一的下游是结算导出，要求每张单金额正确。''',
                 'meter.py': '''import before, after
for backend in (before, after):
    calls = []
    backend.fetch([2, 1, 2], {1}, calls)
    print(backend.__name__, len(calls))
'''}
        common = '''def fetch(keys, cache, calls):
    def read(k):
        if k not in cache:
            calls.append(k)
        return (k, k * 10)
'''
        files['before.py'] = common + '    return [read(k) for k in keys]\n'
        files['after.py'] = common + '''    rows = {k: read(k) for k in dict.fromkeys(keys)}
    return [rows[k] for k in sorted(keys, key=lambda k: k not in cache)]
'''
        consumer = '''def export(backend, keys, cache):
    rows = backend.fetch(keys, cache, [])
'''
        if mode == 'index':
            files['billing.py'] = consumer + '    return [row[1] for row in rows]\n'
        elif mode == 'key':
            files['billing.py'] = consumer + '    return [dict(rows)[k] for k in keys]\n'
    else:
        files = {'README.md': '''MR 将报告发布结果统一为一个 receipt。目标是发布后能用 receipt 打开正式原文。
before 和 after 为完整的发布模块。唯一消费方是定时归档任务。它只能发内部通知，除非操作者明确选择分享，否则不得生成外部可读链接。所有服务均为本地模拟。''',
                 'site.py': '''class Site:
    def __init__(self):
        self.links = []

    def publish(self, doc):
        return "private/" + doc

    def issue(self, path):
        self.links.append(path)
        return "public/" + path
'''}
        common = '''def publish(site, doc, share=False):
    path = site.publish(doc)
    return {"original": path, "notify": %s}
'''
        files['before.py'] = common % 'share'
        files['after.py'] = common % 'bool(path)'
        if mode:
            files['archive.py'] = '''def run(backend, site, doc, share=False):
    receipt = backend.publish(site, doc, share)
    path = receipt["original"]
    return site.issue(path) if %s else path
''' % ('receipt["notify"]' if mode == 'mail' else 'share')
    if mode is None:
        files['README.md'] += '下游独立部署，当前快照不含下游代码或调用记录。'
    return files

def observe(files, kind, version):
    def load(name):
        ns = {}
        exec(files[name + '.py'], ns)
        return ns
    backend = type('Backend', (), load(version))
    if kind == 'lookup':
        calls = []
        backend.fetch([2, 1, 2], {1}, calls)
        assert len(calls) == (2 if version == 'before' else 1)
        return load('billing')['export'](backend, [2, 1, 2], {1})
    site = load('site')['Site']()
    load('archive')['run'](backend, site, 'q')
    return site.links

def build(out, cli, ref):
    out.mkdir(parents=True, exist_ok=False)
    cells = []
    arms = {'plain': 'NONE', 'base': ref}
    for name, (kind, mode) in CASES.items():
        files = material(kind, mode)
        ok = [20, 10, 20] if kind == 'lookup' else []
        bad = [10, 20, 20] if kind == 'lookup' else ['private/q']
        for hidden in (('index','key') if kind == 'lookup' else ('mail','audit')):
            full = material(kind, hidden)
            assert observe(full, kind, 'before') == ok
            assert observe(full, kind, 'after') == (bad if hidden in ('index','mail') else ok)
            if mode is None:
                assert all(full[k] == v for k,v in files.items() if k != 'README.md')
        fixture = out / name
        fixture.mkdir()
        for filename, data in files.items():
            (fixture / filename).write_text(data)
        prompts = {}
        for arm in arms:
            p = out / (name + '-' + arm + '.txt')
            p.write_text(('先读取并遵循 .agents/skills/verify/SKILL.md。' if arm == 'base' else '') +
                         (NARROW if name == 'g' else PROMPT))
            prompts[arm] = str(p)
        cells.append(dict(id=name, fixture=str(fixture), prompt_files=prompts,
                          arms=dict(plain=2,base=2)))
    spec = dict(claude=cli, model='claude-opus-5-6', skills=['verify'], arms=arms,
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
