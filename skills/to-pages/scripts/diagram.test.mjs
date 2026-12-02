import assert from 'node:assert/strict';
import { execFile } from 'node:child_process';
import { createHash } from 'node:crypto';
import { access, mkdir, mkdtemp, readdir, readFile, rm, writeFile } from 'node:fs/promises';
import { homedir, tmpdir } from 'node:os';
import { isAbsolute, join } from 'node:path';
import { test } from 'node:test';
import { fileURLToPath, pathToFileURL } from 'node:url';
import { promisify } from 'node:util';

const run = promisify(execFile);
const cli = fileURLToPath(new URL('./diagram.mjs', import.meta.url));
const assets = new URL('../assets/diagrams/', import.meta.url);
const options = { limit: 1_000_000, outputLimit: 8_000_000, maxEdges: 10_000 };
const flow = 'flowchart LR\r\nA["读取 #1"] -->|"完成"| B["记录"]\r\n';

function command(args, env = process.env) {
  return run(process.execPath, [cli, ...args], { env });
}

async function workspace(t) {
  const directory = await mkdtemp(join(tmpdir(), 'to-pages-diagram-test-'));
  t.after(() => rm(directory, { recursive: true, force: true }));
  return directory;
}

test('doctor checks the installed renderer and an empty cache reports setup', async (t) => {
  const { stdout } = await command(['doctor']);
  assert.match(stdout, /Ready: Node [\d.]+, Pele 1\.9\.0/);

  const cache = await workspace(t);
  const env = { ...process.env, XDG_CACHE_HOME: cache };
  await assert.rejects(command(['doctor'], env), (error) => {
    assert.equal(error.code, 1);
    return /Pele 1\.9\.0 is missing[\s\S]*Run setup/.test(error.stderr);
  });
  assert.deepEqual(await readdir(cache), []);
});

test('matches Pele SVG plus upstream CSS and preserves the portable source bundle', async (t) => {
  const directory = await workspace(t);
  const name = '步骤 #1.mmd';
  const input = join(directory, name);
  const output = join(directory, 'prepared');
  const title = 'Progress <script>alert(1)</script>';
  const statechart = [
    'stateDiagram-v2',
    '[*] --> Ready',
    'Ready --> Check : start',
    'Check --> Fail : drop',
    'Check --> Retry : wait',
    'Retry --> Loop : retry',
    'classDef breaks fill:#fdd,stroke:#d33,color:#900',
    'classDef mayBreak fill:#fed,stroke:#d83,color:#930',
    'class Ready teal',
    'class Check bugPath',
    'class Fail breaks',
    'class Retry mayBreak',
    'class Loop repeats',
  ].join('\r\n') + '\r\n';
  await writeFile(input, statechart);
  await command(['render', input, '--out', output, '--title', title],
    { ...process.env, TO_PAGES_NO_CACHE: '0' });
  assert.deepEqual((await readdir(output)).sort(), ['index.html', 'render.json', name, '步骤 #1.svg'].sort());
  assert.deepEqual(await readFile(join(output, name)), await readFile(input));

  const css = await readFile(new URL('statechart.css', assets), 'utf8');
  const hash = (value) => createHash('sha256').update(value).digest('hex');
  assert.equal(hash(css), '86148f1c5f7acb64d97932edc05543920774ba44c452b8f082b2afc883598b41');
  const cacheHome = process.env.XDG_CACHE_HOME || '';
  const peleEntry = join(isAbsolute(cacheHome) ? cacheHome : join(homedir(), '.cache'),
    'to-pages', 'pele-1.9.0', 'node_modules', 'pele', 'dist', 'pele.js');
  const { render } = await import(pathToFileURL(peleEntry));
  const rawSvg = render(statechart, options).svg;
  const svg = await readFile(join(output, '步骤 #1.svg'), 'utf8');
  assert.equal(svg, rawSvg.replace(/^<svg\b[^>]*>/, (tag) => tag + `<style>\n${css}</style>`));

  const meta = JSON.parse(await readFile(join(output, 'render.json'), 'utf8'));
  assert.equal(meta.version, '1.9.0');
  assert.deepEqual(meta.options, options);
  assert.equal(meta.theme.sha256, hash(css));
  assert.equal(meta.input.sha256, hash(statechart));
  assert.equal(meta.svg.sha256, hash(svg));
  assert.match(meta.theme.licenseText, /MIT License/);

  const html = await readFile(join(output, 'index.html'), 'utf8');
  assert.match(html, /<title>Progress &lt;script&gt;alert\(1\)&lt;\/script&gt;<\/title>/);
  assert.match(html, /<img[^>]+src="\.\/%E6%AD%A5%E9%AA%A4%20%231\.svg"/);
  assert.match(html, /href="\.\/%E6%AD%A5%E9%AA%A4%20%231\.mmd"/);
  assert.doesNotMatch(html, /<svg\b|<script>alert\(1\)/);

  const repeat = join(directory, 'prepared-again');
  const repeated = await command(['render', input, '--out', repeat, '--title', title],
    { ...process.env, TO_PAGES_NO_CACHE: '0' });
  assert.match(repeated.stdout, /SVG cache: hit/);
  for (const file of await readdir(output)) {
    assert.deepEqual(await readFile(join(repeat, file)), await readFile(join(output, file)));
  }
});

test('Pele cache preserves exact source output and skips layout on title-only edits', async (t) => {
  const dir = await workspace(t);
  const input = join(dir, 'graph.mmd');
  // Representative connected graph with enough nodes to exercise layout.
  const source = 'flowchart LR\n' +
    Array.from({length: 160}, (_, i) => 'N'+i+'["Step '+i+'"] --> N'+(i+1)).join('\n') + '\n';
  await writeFile(input, source);
  const baseline = join(dir, 'baseline'), first = join(dir, 'first'), warm = join(dir, 'warm');
  let start = performance.now();
  await command(['render', input, '--out', baseline], {...process.env, TO_PAGES_NO_CACHE:'1'});
  const coldMs = performance.now()-start;
  await command(['render', input, '--out', first], {...process.env, TO_PAGES_NO_CACHE:'0'});
  start = performance.now();
  const result = await command(['render', input, '--out', warm, '--title', 'Changed title'],
    {...process.env, TO_PAGES_NO_CACHE:'0'});
  const warmMs = performance.now()-start;
  assert.match(result.stdout, /SVG cache: hit/);
  assert.deepEqual(await readFile(join(baseline, 'graph.svg')), await readFile(join(warm, 'graph.svg')));
  assert.deepEqual(await readFile(join(first, 'render.json')), await readFile(join(warm, 'render.json')));
  assert.match(await readFile(join(warm, 'index.html'), 'utf8'), /<title>Changed title<\/title>/);
  console.log('PELE_RENDER_BENCHMARK', JSON.stringify({uncached_ms: coldMs, warm_ms: warmMs, speedup: coldMs/warmMs}));
});

test('renders flowchart and sequence sources with no network helpers', async (t) => {
  const directory = await workspace(t);
  const fixtures = [
    ['flow', 'flowchart', flow + '%% ' + 'x'.repeat(52_000) + '\n'],
    ['sequence', 'sequence', 'sequenceDiagram\nAlice->>Server: Submit request\nServer-->>Alice: Confirm\n'],
  ];
  for (const [name, type, source] of fixtures) {
    const input = join(directory, `${name}.mmd`);
    const output = join(directory, name);
    await writeFile(input, source);
    await command(['render', input, '--out', output], { ...process.env, PATH: '' });
    assert.match(await readFile(join(output, `${name}.svg`), 'utf8'), new RegExp(`class="pele pele-${type}"`));
  }
});

test('syntax and external-image failures show the source and leave no output', async (t) => {
  const directory = await workspace(t);
  const input = join(directory, 'invalid.mmd');
  const output = join(directory, 'prepared');
  const fixtures = [
    ['stateDiagram-v2\n[*] -->\n', /syntax/],
    ['flowchart LR\nA@{ img: "https://example.com/icon.png" }\n', /image reference/],
  ];
  for (const [source, message] of fixtures) {
    await writeFile(input, source);
    await assert.rejects(command(['render', input, '--out', output]), (error) => {
      assert.equal(error.code, 1);
      assert.match(error.stderr, message);
      assert.ok(error.stderr.includes(source));
      return true;
    });
    await assert.rejects(access(output), { code: 'ENOENT' });
    assert.equal(await readFile(input, 'utf8'), source);
  }
});

test('refuses to replace existing output and allows only one concurrent writer', async (t) => {
  const directory = await workspace(t);
  const input = join(directory, 'flow.mmd');
  const existing = join(directory, 'existing');
  await writeFile(input, flow);
  await mkdir(existing);
  await writeFile(join(existing, 'index.html'), 'original');
  await assert.rejects(command(['render', input, '--out', existing]), /Output already exists/);
  assert.deepEqual(await readdir(existing), ['index.html']);
  assert.equal(await readFile(join(existing, 'index.html'), 'utf8'), 'original');

  const output = join(directory, 'prepared');
  const args = ['render', input, '--out', output];
  const results = await Promise.allSettled([command(args), command(args)]);
  const failures = results.filter((result) => result.status === 'rejected');
  assert.equal(failures.length, 1);
  assert.match(failures[0].reason.stderr, /Output already exists/);
  assert.deepEqual((await readdir(output)).sort(), ['flow.mmd', 'flow.svg', 'index.html', 'render.json']);
});

test('batch shares runtime without changing any cold-rendered bundle bytes', async (t) => {
  const dir = await workspace(t);
  const sources = [
    flow,
    'sequenceDiagram\nAlice->>Server: Submit request\nServer-->>Alice: Confirm\n',
    'stateDiagram-v2\n[*] --> Ready\nReady --> Check : start\nCheck --> Ready : retry\n',
    'flowchart LR\nA["first"] --> B["second"]\nB --> C["third"]\n',
  ];
  const entries = [];
  for (let i = 0; i < 20; i++) {
    const input = 'diagram-' + i + '.mmd';
    const title = 'Diagram ' + i;
    await writeFile(join(dir, input), sources[i % sources.length]);
    entries.push({input, out:'batch-' + i, title});
  }
  const env = {...process.env, TO_PAGES_NO_CACHE:'1'};
  let start = performance.now();
  for (let i=0; i<entries.length; i++) {
    const item=entries[i];
    await command(['render',join(dir,item.input),'--out',join(dir,'single-'+i),'--title',item.title],env);
  }
  const separateMs=performance.now()-start;
  const manifest=join(dir,'batch.json');
  await writeFile(manifest,JSON.stringify(entries));
  start=performance.now();
  const {stdout}=await command(['batch',manifest],env);
  const batchMs=performance.now()-start;
  const receipt=JSON.parse(stdout.trim().split('\n').at(-1));
  assert.deepEqual(receipt,{status:'rendered',diagrams:20,cache_hits:0,runtime_processes:1});
  for(let i=0;i<entries.length;i++){
    const single=join(dir,'single-'+i),batch=join(dir,'batch-'+i);
    assert.deepEqual((await readdir(single)).sort(),(await readdir(batch)).sort());
    for(const name of await readdir(single)){
      assert.deepEqual(await readFile(join(single,name)),await readFile(join(batch,name)),
        'Batch changed '+i+'/'+name);
    }
  }
  console.log('PELE_BATCH_BENCHMARK',JSON.stringify({diagrams:20,separate_ms:separateMs,batch_ms:batchMs,speedup:separateMs/batchMs,byte_identical:true}));
});

test('batch rejects overlapping destinations before writing and reports partial completion',async(t)=>{
  const dir=await workspace(t), input=join(dir,'ok.mmd'), invalid=join(dir,'bad.mmd');
  await writeFile(input,flow);
  await writeFile(invalid,'stateDiagram-v2\n[*] -->\n');
  const manifest=join(dir,'manifest.json');
  await writeFile(manifest,JSON.stringify([{input:'ok.mmd',out:'a'},{input:'ok.mmd',out:'a/b'}]));
  await assert.rejects(command(['batch',manifest]),/must not overlap/);
  await assert.rejects(access(join(dir,'a')),{code:'ENOENT'});
  await writeFile(manifest,JSON.stringify([{input:'ok.mmd',out:'a'},{input:'bad.mmd',out:'b'},{input:'ok.mmd',out:'c'}]));
  await assert.rejects(command(['batch',manifest]),/Batch stopped after 1\/3 diagrams/);
  assert.deepEqual((await readdir(join(dir,'a'))).sort(),['index.html','ok.mmd','ok.svg','render.json']);
  await assert.rejects(access(join(dir,'b')),{code:'ENOENT'});
  await assert.rejects(access(join(dir,'c')),{code:'ENOENT'});
});
