"""Extract observations only. Judge task answers against rubric.md separately."""
from collections import Counter
import hashlib
import json
import sys
from pathlib import Path
from build import SKILLS

run = Path(sys.argv[1]).resolve()
actors = json.loads((run/'outcomes.json').read_text())['actors']
if not __debug__:
    sys.exit('Run without -O so integrity checks are active.')
expected = Counter({(case, arm): 2 for case in ('stream','list','env','missing','value','translate')
                    for arm in ('plain','full')})
assert Counter((a['cell'], a['arm']) for a in actors) == expected, 'incomplete assignment'
assert len({a['name'] for a in actors}) == len(actors), 'duplicate actor'
seen = set()
for actor in actors:
    assert set(actor['skill_sha256']) == (set(SKILLS) if actor['arm']=='full' else set())
    path = run/'transcripts'/Path(actor['transcript']).name
    digest = hashlib.sha256(path.read_bytes()).hexdigest()
    assert digest not in seen, 'duplicate transcript'
    seen.add(digest)
    events = [json.loads(line) for line in path.read_text().splitlines()]
    init = events[0]
    assert events[-1]['type'] == 'result' and events[-1]['result'] == actor['final']['result']
    assert init['claude_code_version'] == '2.1.358' and not init['mcp_servers']
    assert set(init['tools']) == {'Read','Bash','Skill'}
    assert {e['message']['model'] for e in events if e['type']=='assistant'} == {'claude-opus-5-6'}
    assert not actor['product_changed'] and actor['exit_code']==0 and not actor['final']['is_error']
    visible = sorted(set(init['skills']) & set(SKILLS))
    assert set(actor['skill_sha256']) <= set(visible)
    assert set(visible) - set(actor['skill_sha256']) <= {'verify'}
    calls, loaded, errors = [], [], []
    for e in events:
        if e['type'] not in ('assistant','user'):
            continue
        for c in e['message']['content']:
            if not isinstance(c,dict):
                continue
            if c['type']=='tool_use':
                args = c['input']
                calls.append(args.get('skill') or args.get('file_path') or args.get('command','')[:180])
            if c.get('is_error'):
                errors.append(c['tool_use_id'])
            if e['type']=='user' and c.get('text','').startswith('Base directory for this skill: '):
                name = c['text'].splitlines()[0].split('/')[-1]
                if c['text'].startswith('Base directory for this skill: /work/.claude/skills/'):
                    source = run/'ws'/actor['name']/actor['skills_dir']/name/'SKILL.md'
                    assert hashlib.sha256(source.read_bytes()).hexdigest() == actor['skill_sha256'][name]
                    assert source.read_text().split('---',2)[2].strip() in c['text']
                loaded.append([c['text'].splitlines()[0],len(calls)])
    print(json.dumps(dict(case=actor['cell'],arm=actor['arm'],visible=visible,installed=sorted(actor['skill_sha256']),actions=calls,
          injected=loaded,errors=len(errors),cost_usd=actor['final']['total_cost_usd'],
          transcript_sha256=digest,
          answer=actor['final']['result']),ensure_ascii=False))
