// Browser wiring for the Nox wasm demo. Every control on the
// page is wired here: name / count / pattern / seed feed argv,
// Run re-instantiates demo.wasm, Random seed and Trigger panic
// are real runs with different argv. The Nox program computes
// the points; this file only renders its stdout protocol
// (POINT lines -> canvas, other lines -> the output pane).
//
// initDemo(env) is environment-agnostic so test-node.mjs can
// drive the exact same code with a fake DOM under Node:
//   env.document      document (real or fake)
//   env.loadWasm      () -> Promise<BufferSource> for demo.wasm
//   env.randomSeed    () -> integer seed for the Random button

import { createWasiHost } from './wasi-shim.js';

export function initDemo(env) {
  const doc = env.document;
  const el = (id) => doc.getElementById(id);
  const nameEl = el('name');
  const countEl = el('count');
  const countRangeEl = el('countRange');
  const patternEl = el('pattern');
  const seedEl = el('seed');
  const outputEl = el('output');
  const statusEl = el('status');
  const canvas = el('canvas');
  const ctx = canvas.getContext('2d');

  let modulePromise = null;
  function loadModule() {
    if (!modulePromise) {
      modulePromise = env.loadWasm().then((bytes) => WebAssembly.compile(bytes));
    }
    return modulePromise;
  }

  function draw(points) {
    ctx.clearRect(0, 0, canvas.width, canvas.height);
    ctx.fillStyle = '#10131a';
    ctx.fillRect(0, 0, canvas.width, canvas.height);
    if (points.length > 1) {
      ctx.beginPath();
      ctx.moveTo(points[0].x, points[0].y);
      for (const p of points.slice(1)) ctx.lineTo(p.x, p.y);
      ctx.strokeStyle = 'rgba(145,107,251,0.45)';
      ctx.stroke();
    }
    for (const p of points) {
      ctx.beginPath();
      ctx.arc(p.x, p.y, p.r, 0, Math.PI * 2);
      ctx.fillStyle = `hsl(${p.hue} 80% 65%)`;
      ctx.fill();
    }
  }

  // One run = one fresh instance with fresh argv, like running
  // the native binary again. Returns { exitCode, points, text }.
  async function run(overrides = {}) {
    const name = overrides.name ?? nameEl.value;
    const count = overrides.count ?? countEl.value;
    const pattern = overrides.pattern ?? patternEl.value;
    const seed = overrides.seed ?? seedEl.value;
    let stdout = '';
    let stderr = '';
    const host = createWasiHost({
      args: ['demo.wasm', String(name), String(count), String(pattern), String(seed)],
      onStdout: (t) => { stdout += t; },
      onStderr: (t) => { stderr += t; },
    });
    const started = performance.now();
    const module = await loadModule();
    const instance = await WebAssembly.instantiate(module, {
      wasi_snapshot_preview1: host.imports,
    });
    const exitCode = host.start(instance);
    const ms = performance.now() - started;

    const points = [];
    const textLines = [];
    for (const line of stdout.split('\n')) {
      const m = line.match(/^POINT (-?\d+) (-?\d+) (-?\d+) (-?\d+)$/);
      if (m) {
        points.push({ x: +m[1], y: +m[2], r: +m[3], hue: +m[4] });
      } else if (line !== '') {
        textLines.push(line);
      }
    }
    draw(points);
    outputEl.textContent =
      textLines.join('\n') + (stderr ? `\n[stderr] ${stderr.trimEnd()}` : '');
    statusEl.textContent =
      `exit ${exitCode} · ${points.length} points · ${ms.toFixed(1)} ms` +
      (exitCode === 101 ? ' · Nox panic (proc_exit 101)' : '');
    return { exitCode, points, text: outputEl.textContent, stderr };
  }

  // Keep the last run reachable so tests can await a click.
  const controller = { run, lastRun: null };
  const kick = (overrides) => {
    controller.lastRun = run(overrides).catch((err) => {
      statusEl.textContent = `error: ${err.message}`;
      throw err;
    });
    return controller.lastRun;
  };

  el('run').addEventListener('click', () => kick());
  el('randomSeed').addEventListener('click', () => {
    seedEl.value = String(env.randomSeed());
    kick();
  });
  el('panic').addEventListener('click', () => kick({ pattern: 'panic' }));
  patternEl.addEventListener('change', () => kick());
  nameEl.addEventListener('change', () => kick());
  seedEl.addEventListener('change', () => kick());
  countEl.addEventListener('change', () => {
    countRangeEl.value = countEl.value;
    kick();
  });
  countRangeEl.addEventListener('input', () => {
    countEl.value = countRangeEl.value;
    kick();
  });

  controller.ready = kick(); // draw something on page load
  return controller;
}

// Browser entry point (skipped under Node, where window is absent).
if (typeof window !== 'undefined' && typeof document !== 'undefined') {
  initDemo({
    document,
    loadWasm: async () => {
      const res = await fetch('demo.wasm');
      if (!res.ok) throw new Error(`fetch demo.wasm: HTTP ${res.status}`);
      return res.arrayBuffer();
    },
    randomSeed: () => crypto.getRandomValues(new Uint32Array(1))[0] % 1000000,
  });
}
