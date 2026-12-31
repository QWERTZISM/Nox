// Run a Nox wasm32 module under Node's built-in WASI preview1.
//   node run.mjs demo.wasm مریم 25 wave 7
// Exit code is the module's proc_exit code (101 on Nox panic).
import { WASI } from 'node:wasi';
import { readFile } from 'node:fs/promises';

const file = process.argv[2];
if (!file) {
  console.error('usage: node run.mjs <module.wasm> [args...]');
  process.exit(2);
}
const wasi = new WASI({
  version: 'preview1',
  args: [file, ...process.argv.slice(3)],
  env: {},
});
const bytes = await readFile(file);
const { instance } = await WebAssembly.instantiate(bytes, {
  wasi_snapshot_preview1: wasi.wasiImport,
});
process.exit(wasi.start(instance));
