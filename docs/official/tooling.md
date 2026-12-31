# Tooling (0.122.0)

Two entry points: `./nx`, the Python project/tool launcher
(Python 3.11+ and a sibling `nxc-self` executable), and
`./nxc-self`, the self-hosted compiler driver. The compiler
itself is Nox; `nx` orchestration and the `fmt`/`lint`/`vet`/
`effects`/`doc`/`lsp`/`derive` tools are Python and are labelled
as such. Full depth notes are in
[TOOLING.md](../../TOOLING.md); this page is the command
reference, verified against `./nx --help` and each subcommand's
own usage on this tree.

## `nx` subcommands listed by `./nx --help`

`./nx --help` lists exactly:
`init, lock, fmt, lint, vet, effects, doc, lsp, derive, check,
build, test, run`.

| Command | Usage | What it does |
|---|---|---|
| `nx init` | `nx init [--lib] [path]` | Create a new local Nox project (library with `--lib`). |
| `nx lock` | `nx lock [--native] [--locked]` | Write or verify `nix.lock`; `--locked` verifies without rewriting, `--native` requires native manifest/dependency processing. |
| `nx fmt` | `nx fmt [-l] [-d] [-w\|--check] file.nx...\|dir\|./...\|-` | Canonical formatter. Token/comment/string preserving and idempotent; `-l` lists files that would change, `-d` prints a unified diff, `-w` rewrites in place, `--check` exits 1 listing unformatted files, `-` formats stdin. Malformed source is a located error with no partial output. |
| `nx lint` | `nx lint [--json] file.nx...\|dir\|./...` | Lint findings as `file:line:col: severity[code]: message`, exit 1 on warning/error; `--json` emits schema `nix-findings/1`. (`--checks` is vet-only.) |
| `nx vet` | `nx vet [--checks=a,b] [--json] file.nx...\|dir\|./...` | Go-vet-shaped analyzers; `--checks` selects analyzers, `--json` emits `nix-findings/1`. Vet does not re-run the type checker, so type-dependent analyzers are not claimed. |
| `nx effects` | `nx effects [--json] [--warn-hidden] [--strict] file...` | Inferred effect rows (`fs clock network env random process unsafe ffi io`) and `Result` error sets per function/method/closure plus `<toplevel>`. Unknown/`unsafe`/extern is top, never pure. `--warn-hidden` reports hidden effects (lint L012); `--strict` exits 1 on any hidden effect or unknown callee. Token-stream analysis: imports are not followed, method calls resolve by name, so summaries over-approximate. |
| `nx doc` | `nx doc [-o out.md] file.nx...` | API Markdown from declarations and doc comments, to stdout or `-o` file. |
| `nx lsp` | `nx lsp` (stdio) | Language server over stdio: incremental sync, diagnostics from the real checker with exact ranges, completion, hover, definition, references, rename, document/workspace symbols, semantic tokens, signature help, formatting and range formatting. Analysis is textual over the open document and **rename is scope-blind** — review rename edits before applying them. The server contains no network code. |
| `nx derive` | `nx derive [--check] [--stats] [-o OUT] file...` | Expand `// derive: eq, hash, clone, debug, json, cli` comments into ordinary checked-in Nox in marked regions; `--check` fails if a region is stale. No syntax change, no reflection. |
| `nx check` | `nx check [--locked] [--debug] [--no-cache] [--rebuild] [--self-profile] [--cache-dir DIR] [--tags TAGS] [--target TARGET]` | Type/ownership-check the project. Read-tracked verdict cache (HMAC-sealed; failures never cached) unless `--no-cache`; `--rebuild` ignores and refreshes cached verdicts; `--self-profile` prints per-stage timing JSON to stderr. |
| `nx build` | `nx build [--locked] [--debug] [--separate] [--rebuild] [--tags TAGS] [--target TARGET] [--exe] [--all-targets]` | Build the project. `--target` cross-builds an object, `--exe` with `--target` builds an executable, `--all-targets` cross-builds every target into `build/dist` (zero SDK; `wasm32` is deliberately excluded). |
| `nx test` | `nx test [--locked] [--debug] [--no-cache] [--rebuild] [--self-profile] [--cache-dir DIR] [--json] [--changed FILES] [--tags TAGS] [--target TARGET]` | Run project tests. `--json` emits schema `nix-test-results/1`; `--changed` (repeatable) runs only tests whose import closure reaches the changed files. |
| `nx run` | `nx run [--locked] [--debug] [--separate] [--rebuild] [--tags TAGS] [--target TARGET] [--] [arguments...]` | Build and run the project, forwarding arguments. |

For `check`/`build`/`test`/`run`, `--target` accepts
`armv7, aarch64, riscv64, x86_64, windows, macos, macos-arm64,
wasm32`, and `--tags` takes comma-separated build tags for
`//nix:build` constraints. The verdict-cache directory defaults
to `~/.cache/nix-incremental` or `$NIX_INCREMENTAL_CACHE_DIR`.
Note that `fmt`, `lint`, `vet`, `effects`, `doc`, and `derive`
do not accept `--help`; an unknown flag is an error (exit 2, or
a file error for `doc`), and the usage lines above are the
contract. `nx lsp` with no client simply serves stdio.

## Additional dispatched commands (not in `./nx --help`)

The launcher also dispatches these; they are real but not listed
in the `--help` subcommand set, so they are documented separately
rather than implied to be in it:

- `nx compile [--rebuild|--no-cache|--no-defcache]
  [--cache-dir DIR] [--cache-max-bytes N] [--cache-max-entries N]
  build|obj|lib|asm source.nx -o output [driver options]` —
  content-hash-cached direct driver build (cache in
  `~/.cache/nix-compile` or `$NIX_COMPILE_CACHE_DIR`, LRU-evicted;
  0 = uncapped). Uncacheable invocations fall through to the
  driver. Cross-program definition-cache reuse measured at
  45/51 units for a second program over a sealed
  standard-library closure.
- Registry client: `nx publish|install|search|info|yank|unyank|
  register|keygen|mirror-export|mirror-import|registry-docs|
  registry-serve`, and module proxy `nx proxy|proxy-serve`.
  The shipped registry/proxy is a local/loopback proof; there is
  no public registry, proxy, or domain yet (github.com/QWERTZISM/Nox).
  Installs verify the signed envelope and lockfile pins before
  vendoring; tokens come from the environment or a token file,
  never argv.
- `nx cheader` — translate C headers to Nox bindings.
- `nx profile` — profiler entry point.
- `nx guide|map|show` — agent-facing project guide/map/show.
- `nx cover` — coverage entry point.

Standalone tools not wired into `nx` include
`python3 tools/gen_reference.py` (regenerate the generated API
reference), `python3 tools/c2nix.py` (C-to-Nox transpiler for a
defined subset; output carries an `UNSAFE UNTIL CLEANED`
banner), `python3 tools/gpu_spirv.py` (SPIR-V, see
[targets](targets.md)), `python3 tools/safety_profile.py` and
`python3 tools/wcet.py` (safety profile), and
`python3 tools/tooling/audit.py` (see
[tooling audit](../tooling-audit.md)).

## Compiler driver: `nxc-self`

```text
usage: nxc check|ast|tir|ir|cfg source.nx [--target arch]
nxc build|obj|lib|asm source.nx -o output [-O0|-O2]
    [--target x86_64|aarch64|armv7|riscv64|windows|macos|macos-arm64|wasm32|avr|msp430|cortex-m]
options: --separate --lib --freestanding --custom-allocator
  --strict-threads --audit-heap --audit-send-sync --race
  --diag-json -g [--cpu generic|x86-64-v2|x86-64-v3|x86-64-v4]
  [--libc glibc|musl|mingw|libsystem|system]
```

- Modes: `check` (diagnostics only), `ast`/`tir`/`ir`/`cfg`
  (inspect the named stage), `build` (executable), `obj`
  (object), `lib` (library; with `--lib`, exports Nox functions
  to C as `mini_<name>`), `asm` (assembly).
- `-O0` / `-O2`: optimisation level. `-g`: DWARF function/line
  plus variable locations.
- `--target`: cross-compile target (see [targets](targets.md)
  for the evidence level of each; `./nxc-self --targets` lists
  them). The default is the host target.
- `--cpu generic|x86-64-v2|x86-64-v3|x86-64-v4`: default is
  `generic`; opt-in levels require that CPU at runtime.
- `--libc glibc|musl|mingw|libsystem|system`: C library for
  linking, including bundled-libc cross-linking.
- `--freestanding` / `--custom-allocator`: bare-metal builds
  with the custom allocator contract.
- `--separate`: separate-units compilation.
- `--strict-threads`: reject raw statics at thread boundaries.
- `--audit-heap`: heap audit (live-block reporting).
- `--audit-send-sync`: list every `unsafe impl Send/Sync`.
- `--race`: ThreadSanitizer instrumentation.
- `--diag-json`: one JSON diagnostic object per line
  (file/line/col/severity/message) for agents and editors; text
  diagnostics remain the default.
- `--version`: prints the driver version and LLVM backend,
  e.g. `Nox driver 0.122.0 (LLVM 19.1.1)`.

`nxc-self build` refuses to overwrite an existing output binary;
remove it or pick a new `-o` name before rebuilding. On Windows,
`build`/`obj` additionally need `libLLVM.dll` beside
`nxc-self.exe` or named by `NIX_LLVM_LIB` (see
[install and build](install-build.md)).
