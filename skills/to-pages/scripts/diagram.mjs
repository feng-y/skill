#!/usr/bin/env node
import { spawnSync } from 'node:child_process';
import { createHash } from 'node:crypto';
import { copyFile, lstat, mkdir, mkdtemp, open, readFile, readdir, rename, rm, rmdir, unlink } from 'node:fs/promises';
import { homedir } from 'node:os';
import { basename, dirname, extname, isAbsolute, join, resolve } from 'node:path';
import { fileURLToPath, pathToFileURL } from 'node:url';
import { parseArgs } from 'node:util';

const assets = fileURLToPath(new URL('../assets/diagrams/', import.meta.url));
const peleVersion = '1.9.0';
const cacheHome = process.env.XDG_CACHE_HOME || '';
const cacheRoot = join(isAbsolute(cacheHome) ? cacheHome : join(homedir(), '.cache'), 'to-pages');
const cache = join(cacheRoot, `pele-${peleVersion}`);
const renderOptions = { limit: 1_000_000, outputLimit: 8_000_000, maxEdges: 10_000 };
const themeOrigin = {
  project: 'pstack-claude',
  version: '0.9.155',
  source: 'https://github.com/michael-denyer/pstack-claude/blob/103a68d9a9aa23759d00ad95b01cb78cb8f57772/plugins/pstack/skills/statechart/references/render.md',
  sourceSha256: '8cca446eb0c8f87f2ef7b97c4b149f59aacdc153134b4217c4bcde09b10ac3c4',
  license: 'MIT',
};

const usage = 'Usage: node diagram.mjs setup|doctor\n'
  + '       node diagram.mjs render INPUT.mmd --out OUTPUT_DIRECTORY [--title TITLE]\n'
  + '       node diagram.mjs batch MANIFEST.json';

function sha256(value) {
  return createHash('sha256').update(value).digest('hex');
}

async function pathExists(path) {
  try {
    await lstat(path);
    return true;
  } catch (error) {
    if (error.code === 'ENOENT') return false;
    throw error;
  }
}

async function installedPele() {
  const packageDir = join(cache, 'node_modules', 'pele');
  let manifest;
  try {
    manifest = JSON.parse(await readFile(join(packageDir, 'package.json'), 'utf8'));
  } catch (error) {
    if (error.code === 'ENOENT') throw new Error(`Pele ${peleVersion} is missing from ${cache}. Run setup.`);
    throw new Error(`Cannot read the Pele package in ${cache}: ${error.message}`);
  }
  if (manifest.version !== peleVersion) {
    throw new Error(`Found Pele ${manifest.version} in ${cache}; expected ${peleVersion}.`);
  }
  return { packageDir, version: manifest.version };
}

async function loadPele() {
  const { packageDir, version } = await installedPele();
  try {
    const { render } = await import(pathToFileURL(join(packageDir, 'dist', 'pele.js')));
    if (typeof render !== 'function') throw new Error('missing render() export');
    return { render, version };
  } catch (error) {
    throw new Error(`Cannot load Pele ${version} from ${cache}: ${error.message}`);
  }
}

function themedSvg(svg, css) {
  const openingTag = /^<svg\b[^>]*>/.exec(svg)?.[0];
  if (!openingTag || !svg.endsWith('</svg>')) throw new Error('Pele did not return a complete SVG.');
  // An image reference would leave the standalone SVG dependent on another file or site.
  if (/<image\b/i.test(svg)) {
    throw new Error('The SVG contains an image reference. Use a diagram whose SVG is self-contained.');
  }
  return openingTag + '<style>\n' + css + '</style>' + svg.slice(openingTag.length);
}

async function doctor() {
  const { render, version } = await loadPele();
  const css = await readFile(join(assets, 'statechart.css'), 'utf8');
  themedSvg(render('stateDiagram-v2\n[*] --> Ready', renderOptions).svg, css);
  console.log(`Ready: Node ${process.versions.node}, Pele ${version} (${cache})`);
}

async function setup() {
  if (await pathExists(cache)) {
    try {
      await doctor();
    } catch (error) {
      throw new Error(`${error.message}\nMove the existing cache directory aside and run setup again: ${cache}`);
    }
    return;
  }

  await mkdir(cacheRoot, { recursive: true });
  const staging = await mkdtemp(join(cacheRoot, 'pele-install-'));
  try {
    await Promise.all(['package.json', 'package-lock.json'].map((file) =>
      copyFile(join(assets, file), join(staging, file))));
    const result = spawnSync('npm', [
      'ci', '--prefix', staging, '--cache', join(cacheRoot, 'npm'),
      '--ignore-scripts', '--no-audit', '--no-fund', '--no-global', '--no-update-notifier',
    ], { stdio: 'inherit' });
    if (result.error?.code === 'ENOENT') throw new Error('npm is required for setup. Install npm and run setup again.');
    if (result.error) throw result.error;
    if (result.status !== 0) throw new Error('npm ci failed. See the npm output above and retry setup.');

    try {
      await rename(staging, cache);
    } catch (error) {
      // A concurrent setup may already have installed the same locked package.
      if (error.code !== 'EEXIST' && error.code !== 'ENOTEMPTY') throw error;
    }
    await doctor();
  } finally {
    await rm(staging, { recursive: true, force: true });
  }
}

function escapeHtml(text) {
  return text.replaceAll('&', '&amp;').replaceAll('<', '&lt;').replaceAll('>', '&gt;')
    .replaceAll('"', '&quot;').replaceAll("'", '&#39;');
}

async function writeOutput(output, files) {
  await mkdir(dirname(output), { recursive: true });
  try {
    await mkdir(output);
  } catch (error) {
    if (error.code === 'EEXIST') throw new Error(`Output already exists: ${output}. Choose a new directory.`);
    throw error;
  }
  const created = [];
  try {
    for (const [name, content] of files) {
      const path = join(output, name);
      const handle = await open(path, 'wx');
      created.push(path);
      try {
        await handle.writeFile(content);
      } finally {
        await handle.close();
      }
    }
  } catch (error) {
    await Promise.allSettled(created.map((path) => unlink(path)));
    await rmdir(output).catch(() => {});
    throw error;
  }
}

// Cache only SVG layout; source name, title and viewer are assembled each time.
async function fingerprintTree(root, dir) {
  // Reuse the content fingerprint only while the exact installed tree's
  // file identities remain unchanged. ctime, inode and nanosecond mtime
  // invalidate normal rewrites, replacement and package upgrades.
  const files = [];
  async function walk(folder, prefix = '') {
    const names = (await readdir(folder)).sort();
    const entries = await Promise.all(names.map(async name => {
      const path = join(folder, name);
      return { path, rel: prefix + name, info: await lstat(path, { bigint: true }) };
    }));
    for (const {path, rel, info} of entries) {
      if (info.isDirectory()) await walk(path, rel + '/');
      else if (info.isFile()) files.push({path, rel, identity: [
        info.dev, info.ino, info.mode, info.size, info.mtimeNs, info.ctimeNs
      ].map(String)});
      else throw new Error('Nonregular renderer package entry');
    }
  }
  await walk(root);
  const identity = sha256(JSON.stringify([root, files.map(({rel, identity}) => [rel, identity])]));
  const marker = join(dir, 'pele-package-fingerprint.json');
  try {
    const info = await lstat(marker);
    if (info.isFile() && info.uid === process.getuid() && !(info.mode & 0o077) && info.size < 1024) {
      const cached = JSON.parse(await readFile(marker, 'utf8'));
      if (cached.identity === identity && /^[0-9a-f]{64}$/.test(cached.digest)) return cached.digest;
    }
  } catch {}
  const hash = createHash('sha256');
  for (const {path, rel, identity: before} of files) {
    const data = await readFile(path);
    const after = await lstat(path, { bigint: true });
    if (!after.isFile() || JSON.stringify(before) !== JSON.stringify([
      after.dev, after.ino, after.mode, after.size, after.mtimeNs, after.ctimeNs
    ].map(String))) throw new Error('Renderer package changed during fingerprint');
    hash.update(JSON.stringify([rel, sha256(data)]));
  }
  const digest = hash.digest('hex');
  let staging;
  try {
    staging = await mkdtemp(join(dir, 'fingerprint-'));
    const tmp = join(staging, 'identity');
    const handle = await open(tmp, 'wx', 0o600);
    try { await handle.writeFile(JSON.stringify({identity,digest})); } finally { await handle.close(); }
    await rename(tmp, marker);
  } finally {
    if (staging) await rm(staging, { recursive: true, force: true }).catch(() => {});
  }
  return digest;
}

async function svgCacheIdentity(css, packageDir) {
  if (process.env.TO_PAGES_NO_CACHE === '1') return null;
  try {
    const dir = join(cacheRoot, 'render-svg');
    await mkdir(dir, { recursive: true, mode: 0o700 });
    const info = await lstat(dir);
    if (!info.isDirectory() || info.uid !== process.getuid() || (info.mode & 0o077)) return null;
    const identity = [
      process.versions.node, renderOptions, sha256(css),
      sha256(await readFile(fileURLToPath(import.meta.url))),
      await fingerprintTree(packageDir, dir),
    ];
    return { dir, identity };

  } catch {
    return null;
  }
}

async function readCachedSvg(path) {
  if (!path) return null;
  try {
    const info = await lstat(path);
    if (!info.isFile() || info.uid !== process.getuid() || (info.mode & 0o077) || info.size > 10_000_000) return null;
    const data = await readFile(path, 'utf8');
    const newline = data.indexOf('\n');
    const svg = data.slice(newline + 1);
    if (newline === 64 && sha256(svg) === data.slice(0, newline) &&
        /^<svg\b/.test(svg) && svg.endsWith('</svg>') && !/<image\b/i.test(svg)) return svg;
  } catch {}
  return null;
}

async function writeCachedSvg(path, svg) {
  if (!path || Buffer.byteLength(svg) > 8_500_000) return;
  let staging;
  try {
    const dir = dirname(path);
    staging = await mkdtemp(join(dir, 'write-'));
    const tmp = join(staging, 'svg');
    const handle = await open(tmp, 'wx', 0o600);
    try { await handle.writeFile(sha256(svg) + '\n' + svg); } finally { await handle.close(); }
    await rename(tmp, path);
    const entries = [];
    for (const name of await readdir(dir)) {
      if (!/^[0-9a-f]{64}\.svg$/.test(name)) continue;
      const file = join(dir, name);
      const info = await lstat(file).catch(() => null);
      if (info?.isFile()) entries.push({ file, size: info.size, time: info.mtimeMs });
    }
    entries.sort((a, b) => a.time - b.time);
    let size = entries.reduce((sum, entry) => sum + entry.size, 0);
    while (entries.length > 128 || size > 64 * 1024 * 1024) {
      const entry = entries.shift();
      size -= entry.size;
      await unlink(entry.file).catch(() => {});
    }
  } catch {
    // Cache failure is not a rendering failure.
  } finally {
    if (staging) await rm(staging, { recursive: true, force: true }).catch(() => {});
  }
}

async function renderSession() {
  const { packageDir, version } = await installedPele();
  const [css, licenseText, template] = await Promise.all([
    readFile(join(assets, 'statechart.css'), 'utf8'),
    readFile(join(assets, 'LICENSE.pstack'), 'utf8'),
    readFile(join(assets, 'viewer.html'), 'utf8'),
  ]);
  const identity = await svgCacheIdentity(css, packageDir);
  // Import Pele at most once, and only if any diagram actually needs layout.
  let renderer;
  return { version, css, licenseText, template, identity,
    async render(source) {
      if (!renderer) renderer = (await loadPele()).render;
      return themedSvg(renderer(source, renderOptions).svg, css);
    },
  };
}

async function renderDiagram(input, output, title, session) {
  const extension = extname(input);
  if (extension.toLowerCase() !== '.mmd') throw new Error('Input must be a .mmd file.');
  if (await pathExists(output)) throw new Error(`Output already exists: ${output}. Choose a new directory.`);
  const original = await readFile(input);
  const {version, css, licenseText, template, identity} = session;
  let source;
  try {
    source = new TextDecoder('utf-8', { fatal: true, ignoreBOM: true }).decode(original);
  } catch {
    throw new Error(`Input is not valid UTF-8: ${input}`);
  }

  const key = identity ? join(identity.dir, sha256(JSON.stringify([identity.identity, sha256(original)])) + '.svg') : null;
  let svg = await readCachedSvg(key);
  const cacheHit = svg !== null;
  if (!cacheHit) {
    try {
      svg = await session.render(source);
    } catch (error) {
      throw new Error(`Could not render ${input}${error.code ? ` (${error.code})` : ''}: ${error.message}\n\nMermaid source:\n${source}`);
    }
    await writeCachedSvg(key, svg);
  }

  const stem = basename(input, extension);
  const sourceName = basename(input);
  const svgName = `${stem}.svg`;
  const replacements = {
    TITLE: escapeHtml(title ?? stem),
    SOURCE: escapeHtml(source),
    SOURCE_URL: `./${encodeURIComponent(sourceName)}`,
    SVG_URL: `./${encodeURIComponent(svgName)}`,
  };
  const viewer = template.replace(/\{\{([A-Z_]+)\}\}/g, (_, key) => replacements[key]);
  const provenance = {
    renderer: 'pele',
    version,
    options: renderOptions,
    theme: { ...themeOrigin, sha256: sha256(css), licenseText },
    input: { name: sourceName, sha256: sha256(original) },
    svg: { name: svgName, sha256: sha256(svg) },
  };
  await writeOutput(output, [
    [sourceName, original],
    [svgName, svg],
    ['render.json', JSON.stringify(provenance, null, 2) + '\n'],
    ['index.html', viewer],
  ]);
  console.log(`Rendered ${join(output, 'index.html')} (SVG cache: ${cacheHit ? 'hit' : 'miss'})`);
  return cacheHit;
}

async function renderBatch(manifest) {
  const root = dirname(manifest);
  const entries = JSON.parse(await readFile(manifest, 'utf8'));
  if (!Array.isArray(entries) || entries.length < 1 || entries.length > 100) {
    throw new Error('Batch manifest must contain 1-100 entries.');
  }
  const seen = new Set();
  const items = [];
  // Validate all requested paths before writing any output.
  for (const entry of entries) {
    if (!entry || typeof entry !== 'object' || Array.isArray(entry)
        || Object.keys(entry).some(k => !['input', 'out', 'title'].includes(k))
        || typeof entry.input !== 'string' || !entry.input
        || typeof entry.out !== 'string' || !entry.out
        || (entry.title !== undefined && typeof entry.title !== 'string')) {
      throw new Error('Invalid batch entry: expected input, out and optional title.');
    }
    const input = resolve(root, entry.input), output = resolve(root, entry.out);
    if (extname(input).toLowerCase() !== '.mmd') throw new Error('Input must be a .mmd file.');
    if (!(await lstat(input)).isFile()) throw new Error('Batch input must be a regular file.');
    if (seen.has(output) || await pathExists(output)) throw new Error('Duplicate or existing batch output: ' + output);
    for (const other of seen) {
      if (output.startsWith(other + '/') || other.startsWith(output + '/')) {
        throw new Error('Batch output directories must not overlap.');
      }
    }
    seen.add(output);
    items.push({input, output, title:entry.title});
  }
  const session = await renderSession();
  let completed = 0, hits = 0;
  try {
    // Sequential calls within one runtime preserve Pele's deterministic
    // layout and avoid interleaving any internal renderer state.
    for (const item of items) {
      if (await renderDiagram(item.input,item.output,item.title,session)) hits++;
      completed++;
    }
  } catch (error) {
    throw new Error('Batch stopped after ' + completed + '/' + items.length + ' diagrams. ' + error.message);
  }
  console.log(JSON.stringify({status:'rendered', diagrams:completed, cache_hits:hits, runtime_processes:1}));
}

async function main() {
  if (Number(process.versions.node.split('.')[0]) < 20) {
    throw new Error('Use Node.js 20 or later to run diagram.mjs. Node.js 22 is supported.');
  }
  const [command, ...args] = process.argv.slice(2);
  if (command === '--help' && args.length === 0) {
    console.log(usage);
  } else if (command === 'setup' && args.length === 0) {
    await setup();
  } else if (command === 'doctor' && args.length === 0) {
    await doctor();
  } else if (command === 'render') {
    const { values, positionals } = parseArgs({
      args,
      options: { out: { type: 'string' }, title: { type: 'string' } },
      allowPositionals: true,
    });
    if (positionals.length !== 1 || !values.out) throw new Error(usage);
    await renderDiagram(resolve(positionals[0]), resolve(values.out), values.title, await renderSession());
  } else if (command === 'batch' && args.length === 1) {
    await renderBatch(resolve(args[0]));
  } else {
    throw new Error(usage);
  }
}

try {
  await main();
} catch (error) {
  console.error(error.message);
  process.exitCode = 1;
}
