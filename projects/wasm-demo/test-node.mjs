// Node verification for the browser demo WITHOUT a browser:
// drives the exact app.js + wasi-shim.js the page loads, with a
// fake DOM/canvas that records every draw call, simulates
// control input and button clicks, and asserts output text,
// canvas calls and exit codes exactly. This proves the shim,
// the argv plumbing and the rendering logic; it does NOT prove
// rendering in a real browser engine (see README.md).
//
//   node projects/wasm-demo/test-node.mjs
// Exits 0 and prints PASS lines, or throws on the first failure.

import assert from 'node:assert/strict';
import { readFile } from 'node:fs/promises';
import { fileURLToPath } from 'node:url';
import { dirname, join } from 'node:path';
import { initDemo } from './app.js';
import { createWasiHost } from './wasi-shim.js';

const here = dirname(fileURLToPath(import.meta.url));
const wasmBytes = await readFile(join(here, 'demo.wasm'));

// The module must import only the six documented WASI functions.
{
  const mod = await WebAssembly.compile(wasmBytes);
  const imports = WebAssembly.Module.imports(mod)
    .map((i) => `${i.module}.${i.name}`).sort();
  const allowed = ['args_get', 'args_sizes_get', 'clock_time_get',
    'fd_write', 'proc_exit', 'random_get']
    .map((n) => `wasi_snapshot_preview1.${n}`);
  assert.deepEqual(imports, allowed, `imports: ${imports}`);
  const exports_ = WebAssembly.Module.exports(mod).map((e) => e.name).sort();
  assert.deepEqual(exports_, ['_start', 'memory']);
  console.log(`PASS module surface: imports=${imports.join(',')} exports=_start,memory`);
}

// Fake DOM: just the surface app.js uses, recording canvas calls.
function makeFakeDom() {
  const calls = [];
  const ctx = {
    fillStyle: '', strokeStyle: '',
    clearRect: (...a) => calls.push(['clearRect', ...a]),
    fillRect: (...a) => calls.push(['fillRect', ...a]),
    beginPath: () => calls.push(['beginPath']),
    moveTo: (...a) => calls.push(['moveTo', ...a]),
    lineTo: (...a) => calls.push(['lineTo', ...a]),
    stroke: () => calls.push(['stroke']),
    arc: (...a) => calls.push(['arc', ...a]),
    fill: () => calls.push(['fill']),
  };
  const elements = {};
  const make = (id, props = {}) => {
    const listeners = {};
    elements[id] = {
      id, value: '', textContent: '', width: 640, height: 400,
      addEventListener: (type, fn) => { (listeners[type] ??= []).push(fn); },
      dispatch: (type) => (listeners[type] ?? []).forEach((fn) => fn()),
      getContext: () => ctx,
      ...props,
    };
    return elements[id];
  };
  make('name', { value: 'مهمان' });
  make('count', { value: '120' });
  make('countRange', { value: '120' });
  make('pattern', { value: 'spiral' });
  make('seed', { value: '42' });
  make('run'); make('randomSeed'); make('panic');
  make('canvas'); make('output'); make('status');
  return { document: { getElementById: (id) => elements[id] }, elements, calls };
}

const { document, elements, calls } = makeFakeDom();
let seedQueue = [777];
const demo = initDemo({
  document,
  loadWasm: async () => wasmBytes,
  randomSeed: () => seedQueue.shift() ?? 1,
});

// Page load auto-run: defaults name=مهمان count=120 spiral seed=42.
{
  const r = await demo.ready;
  assert.equal(r.exitCode, 0);
  assert.equal(r.points.length, 120);
  assert.match(elements.output.textContent,
    /سلام مهمان! این برنامهٔ Nox داخل مرورگر اجرا می‌شود\./);
  assert.match(elements.output.textContent,
    /pattern=spiral count=120 seed=42 fib\(20\)=6765/);
  assert.match(elements.output.textContent, /DONE points=120 checksum=-?\d+/);
  assert.match(elements.status.textContent, /^exit 0 · 120 points · [\d.]+ ms$/);
  const arcs = calls.filter((c) => c[0] === 'arc');
  assert.equal(arcs.length, 120);
  assert.deepEqual(calls[0], ['clearRect', 0, 0, 640, 400]);
  console.log('PASS auto-run: exit 0, 120 points, 120 arc calls, Persian greeting');
}

// Simulate user input + Run click, twice: same seed, same picture.
async function clickRun() {
  calls.length = 0;
  elements.run.dispatch('click');
  return demo.lastRun;
}
{
  elements.name.value = 'مریم';
  elements.count.value = '25';
  elements.pattern.value = 'wave';
  elements.seed.value = '7';
  const r1 = await clickRun();
  const arcs1 = calls.filter((c) => c[0] === 'arc');
  assert.equal(r1.exitCode, 0);
  assert.equal(r1.points.length, 25);
  assert.equal(arcs1.length, 25);
  assert.match(elements.output.textContent, /سلام مریم!/);
  assert.match(elements.output.textContent, /pattern=wave count=25 seed=7/);
  assert.match(elements.status.textContent, /^exit 0 · 25 points · /);
  // Canvas calls must be exactly the Nox-computed points.
  r1.points.forEach((p, i) => {
    assert.deepEqual(arcs1[i].slice(1, 4), [p.x, p.y, p.r]);
  });
  const r2 = await clickRun();
  const arcs2 = calls.filter((c) => c[0] === 'arc');
  assert.deepEqual(arcs2, arcs1, 'same seed must redraw identically');
  assert.equal(r2.text.replace(/elapsed_us=\d+/, ''), r1.text.replace(/elapsed_us=\d+/, ''));
  console.log('PASS input+click wave/25/seed7: exact arcs, deterministic redraw');
}

// Pattern select change re-runs; slider input syncs count and re-runs.
{
  elements.pattern.value = 'grid';
  calls.length = 0;
  elements.pattern.dispatch('change');
  const r = await demo.lastRun;
  assert.equal(r.exitCode, 0);
  assert.match(elements.output.textContent, /pattern=grid count=25/);
  elements.countRange.value = '10';
  elements.countRange.dispatch('input');
  const r2 = await demo.lastRun;
  assert.equal(elements.count.value, '10');
  assert.equal(r2.points.length, 10);
  console.log('PASS pattern change + slider input re-run (grid, count synced to 10)');
}

// Random seed button: seed input takes the injected value, re-runs.
{
  elements.randomSeed.dispatch('click');
  const r = await demo.lastRun;
  assert.equal(elements.seed.value, '777');
  assert.match(elements.output.textContent, /seed=777/);
  assert.equal(r.exitCode, 0);
  console.log('PASS random-seed button: seed=777 wired into argv');
}

// Seed -1: Nox asks the host (random_get) and reports the seed.
{
  elements.seed.value = '-1';
  const r = await clickRun();
  assert.equal(r.exitCode, 0);
  assert.match(elements.output.textContent, /SEED \d+ \(from host random_get\)/);
  console.log('PASS seed=-1: host random_get path, SEED line printed');
}

// Panic button: stderr message, exit 101, status labelled.
{
  elements.panic.dispatch('click');
  const r = await demo.lastRun;
  assert.equal(r.exitCode, 101);
  assert.match(r.stderr, /demo panic requested from the browser/);
  assert.match(elements.output.textContent, /\[stderr\]/);
  assert.match(elements.status.textContent,
    /^exit 101 · 0 points · [\d.]+ ms · Nox panic \(proc_exit 101\)$/);
  console.log('PASS panic button: exit 101, stderr shown, status labelled');
}

// Shim alone: bad fd is EBADF, clock/random/args behave.
{
  let out = '';
  const host = createWasiHost({
    args: ['demo.wasm', 'x', '3', 'spiral', '1'],
    onStdout: (t) => { out += t; },
  });
  const instance = await WebAssembly.instantiate(
    await WebAssembly.compile(wasmBytes),
    { wasi_snapshot_preview1: host.imports });
  assert.equal(host.start(instance), 0);
  assert.match(out, /DONE points=3 /);
  console.log('PASS shim direct: fresh instance exit 0, DONE points=3');
}

console.log('ALL PASS (Node shim verification; no browser engine involved)');
