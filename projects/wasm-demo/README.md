# Nox wasm32 browser demo

A genuinely interactive page: every control re-runs the Nox
program (`demo.nx`, compiled to `demo.wasm`) with new argv, and
the canvas draws the points the Nox program computed. No mock
chrome — name, point count (number + slider), pattern
(spiral/wave/grid), seed, Run, Random seed and Trigger panic
are all wired in `app.js`.

## Files

| file | what |
| --- | --- |
| `demo.nx` | the Nox program; argv = `<name> <count> <pattern> <seed>`, prints `POINT x y r hue` lines plus Persian greeting/summary |
| `demo.wasm` | built module (16,760 B, gzip 7,053 B), NOT in source zip — run `build.sh` first (or use separate artifact); imports exactly the six WASI preview1 functions, exports `memory` + `_start` |
| `wasi-shim.js` | dependency-free WASI preview1 shim (the six imports); same file in browser and Node |
| `app.js` | page wiring + canvas rendering; `initDemo(env)` is environment-agnostic for testing |
| `index.html` | the page |
| `build.sh` | rebuilds `demo.wasm` |
| `run.mjs` | runs any Nox wasm module under Node's built-in WASI |
| `test-node.mjs` | Node verification harness (fake DOM/canvas) |

## Build and run in a browser

From the tree root:

```bash
./nxc-self build projects/wasm-demo/demo.nx --target wasm32 \
    -o projects/wasm-demo/demo.wasm
# or: projects/wasm-demo/build.sh
cd projects/wasm-demo
python3 -m http.server 8000
# open http://localhost:8000/
```

Serve over HTTP: `fetch('demo.wasm')` does not load from
`file://` in most browsers. Any static file server works; the
page needs no build step and no dependencies.

## Run without a browser

```bash
node projects/wasm-demo/run.mjs projects/wasm-demo/demo.wasm مریم 25 wave 7
node projects/wasm-demo/test-node.mjs
```

`demo.nx` is a wasm-target program: it externs the runtime seam
symbols `nix_wasm_now_ns` / `nix_wasm_random_u64`, so it does
not link natively (undefined reference) — that is expected, see
`../../WASM.md`. Seed `-1` makes the program ask the host for
randomness (`random_get`); any other seed is deterministic.
Pattern `panic` demonstrates panic semantics: message on
stderr, exit 101 via `proc_exit`.

## Verification level (labelled)

Verified 28 Dec 2026 by `test-node.mjs` under Node v24.22.1:
the exact `app.js` + `wasi-shim.js` the page loads, driven
through a fake DOM/canvas that records draw calls — auto-run,
input + Run click (exact arc coordinates, deterministic
redraw), pattern change, slider sync, Random seed, seed `-1`
host-random path, panic exit 101, module import/export surface.
All 8 checks PASS.

**Demo page not browser-verified:** no screenshot exists and
real-browser rendering of this page (layout, canvas pixels)
is untested. Item 28-E did execute a hello wasm module in
headless Chrome for Testing 161.0.8207.0 through this shim
over loopback HTTP (`tests/item28e_tools_targets.py`, stdout
`42`, exit 0), so `fetch` + instantiate + shim stdout are
browser-proven for that module; the demo UI is not.
