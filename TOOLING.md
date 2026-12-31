# Tooling — Go parity (0.98)

Go tooling parity depth: `nx fmt`, `nx vet`, the module proxy
protocol (`nx proxy` / `nx proxy-serve`, `NXPROXY`), build
tags/constraints (`//nix:build`), and one-command cross-compile
of every target with zero SDK (`nx build --all-targets`).
Proof is in `tests/tooling_parity.py` (loopback only); a worked
example is `examples/tooling.nx`. Tooling lives in the Python
launcher layer (`tools/nix_tool.py`, `tools/tooling/`,
`tools/proxy.py`) like `nx cover` and the registry client; the
compiler itself is unchanged in this release, so self-hosting
and example IR parity carry over modulo the version string.

## `nx fmt` (gofmt depth)

```
nx fmt file.nx...          # formatted text to stdout
nx fmt -l ./...            # list files that would change
nx fmt -d file.nx          # unified diff
nx fmt -w dir              # rewrite in place (recursive)
nx fmt --check ./...       # exit 1, list unformatted (CI)
printf 'let x=1;\n' | nx fmt -
```

File arguments may be files, directories (recursive `*.nx`), or
`./...`. The formatter is token-preserving (comments and string
literals byte for byte) except that contiguous single-line
imports are sorted by path (goimports shape); it canonicalizes
indentation, intra-line spacing, blank-line runs, trailing
whitespace, trailing-comment alignment within a block, `case`/
`default` dedent inside `switch`, `} else {` joining, ternary
`? :` spacing, `->`/`=>`/`...`/`?.`/`++`/`--` spacing, and
nested generics (`Vector<Vector<int>>` stays tight). Block
comments (`/* ... */`) are preserved verbatim. Idempotence is a
gate: `fmt(fmt(x)) == fmt(x)` and token preservation are checked
over the whole shipped `.nx` corpus in
`tests/tooling_parity.py`. There is no line-length rewrapping
(gofmt does not rewrap either) and no import adding/removing
(no goimports dependency inference).

## `nx vet` (go vet depth)

```
nx vet ./...
nx vet --checks=printf,divzero file.nx
nx vet --json dir
```

Analyzers (token-stream, deliberately narrow — false positives
are worse than misses): `printf` (format verbs vs argument
count/kind, `%[n]d` indexes, unknown verbs), `unreachable`,
`unused` (binding + import alias), `shadow`, `divzero`
(constant `/0`, `%0`), `shift` (negative or `>= 64` constant
count), `selfassign`, `boolcompare` (`x == true`),
`nilcompare` (`x == null` — Nox has no null), `appenddiscard`
(discarded pure result), `deferloop` (defer in a loop runs at
function exit), `lockcopy` (copying a `Mutex`/`RwLock`/`Once`/
`WaitGroup` value), `structtag` (malformed `// tag: key:"v"`
annotation), `loopvar` (closure capturing the loop variable).
Findings print `file:line:col: warning[V###]: message` and exit
1; `--json` emits the same findings as JSON. Vet does not
re-run the type checker, so type-dependent Go analyzers
(e.g. `atomic`, `ifaceassert`) have no analogue and are not
claimed.

## `nx effects` (inferred effects, item 11)

```
nx effects [--json] [--warn-hidden] [--strict] file...
```

Blood's `needs`/`fails` rows adapted with no syntax change: plain
functions stay plain, nothing is mandatory, and no program is
rejected by default. The analyzer infers per function/method/
closure (plus `<toplevel>`) a transitive effect summary over
`fs clock network env random process unsafe ffi io`, plus an
inferred error set from `Result<T,E>` types. Unknown callees,
calls through values, `unsafe` blocks and extern calls are top
(all effects); unknown also sets `unknown=true`. Hidden effects
(transitive-only, or a pure-sounding name that performs effects)
warn as lint `L012` when enabled (`--warn-hidden`, or
`NIX_EFFECTS_LINT=warn|error`; default off in plain lint,
`--strict` exits 1). Token-stream analysis: imports are not
followed and method calls resolve by name, so summaries
over-approximate rather than understate. Test substitution is
library-level: `std/testing_fakes.nx` provides `MemFs`,
`FakeClock` and `FakeNetwork` plain classes.

## Build tags / constraints (`//go:build` depth)

```Nox
//nix:build linux && amd64

namespace platform_linux;
```

- `//nix:build <expr>` in the leading comment block, followed
  by a blank line (Go's rule). Expressions use `&&`, `||`, `!`
  and parentheses; multiple lines are ANDed. The legacy
  `// +build linux,windows amd64` form (comma = OR, space =
  AND) is also accepted.
- Filename suffixes constrain like Go: `name_linux.nx`,
  `name_amd64.nx`, `name_windows_amd64.nx`, `name_unix.nx`
  (last one/two components when they name a known GOOS/GOARCH).
- Tag set per target: GOOS (`linux`/`windows`/`darwin`, plus
  `macos` alias), GOARCH (`amd64`/`arm64`/`arm`/`riscv64`),
  `unix` on linux/darwin, release tags `nix0_98` and every
  earlier minor in the supported window (like Go's `go1.x`
  tags), plus user tags from `nx build --tags feature_x,race`
  (also `check`/`test`/`run`).
- Excluded files are not staged for compilation and are listed
  on stderr; importing an excluded file is a compile error.
  `main.nx` excluded for the target is an error. Test files
  (`tests/*.nx`) are filtered the same way. Unknown tags are
  simply unsatisfied (Go semantics); malformed expressions are
  `file:line` errors. The lockfile and package digest still
  cover every file, so constraints never stale a lock.

## Module proxy protocol (GOPROXY depth)

```
nx proxy-serve --mirror DIR [--host 127.0.0.1] [--port 8735]
NXPROXY=http://127.0.0.1:8735 nx proxy list mathlib
NXPROXY=http://127.0.0.1:8735 nx proxy latest mathlib
NXPROXY=http://127.0.0.1:8735 nx proxy download mathlib@1.2.0
NXPROXY=http://127.0.0.1:8735 nx install mathlib@^1.0.0
nx install --proxy https://proxy.example mathlib
```

Server: serves a verified registry mirror (`nx mirror-export`
layout) over the Go-shaped protocol — `GET /<name>/@v/list`
(yanked excluded), `/<name>/@v/<ver>.info` (JSON `Version`,
`Time`, `Yanked`, plus `Sha256`/`Signature`/`PublicKey`/
`Description`/`Dependencies`/`Api` extensions),
`/<name>/@v/<ver>.mod` (the package `nix.toml`),
`/<name>/@v/<ver>.zip` (deterministic zip under
`<name>@<ver>/`, with `X-Nox-Sha256`/`-Signature`/`-Public-Key`
headers), `/<name>/@latest`, `/sumdb/lookup/<name>@<ver>`
(envelope + zip SHA-256 lines), `/healthz`. Every envelope is
checksum+signature verified before serving; an unverifiable
version is never served. Unknown name/version is 404.

Client: `NXPROXY` is a comma-separated fallback list (404/410
falls through to the next proxy, Go semantics); `off` forbids
proxy use and `direct` is refused with a labelled error (no VCS
fetching exists). Downloads are verified end to end — the
reconstructed signed envelope must hash to the `.info` `Sha256`
and pass Ed25519 verification — before anything is cached
(`~/.cache/nix-proxy`, `--cache-dir` / `NIX_PROXY_CACHE`) or
installed. `nx install --proxy` / `NXPROXY` resolves through
the proxy (transitive dependencies included) and vendors +
locks exactly like a registry install. No public proxy exists
(domain github.com/QWERTZISM/Nox, same as the registry); plain HTTP is for
loopback/private use, HTTPS URLs verify certificates.

## Cross-compile: one command, all targets, zero SDK

```
nx build --all-targets [--tags feature_x]
nx build --target windows --exe
```

`--all-targets` builds an executable for every driver target —
`x86_64`, `aarch64`, `armv7`, `riscv64`, `windows`, `macos`,
`macos-arm64` — against the bundled libc headers/stubs (0.88):
no cross sysroot, no mingw, no Apple SDK. Build constraints are
re-evaluated per target. Products land in
`build/dist/<target>/<name>[.exe]` with `build/dist/
manifest.json` (SHA-256, size, excluded files per target).
`--target <t>` alone keeps its historical object (`.o`)
meaning; `--exe` makes it an executable. The host still needs
clang/ld.lld as the linker (documented in `libc/README.md`);
zero SDK means no target SDK/sysroot, not no linker. Native
Windows/macOS execution smoke is still owed (link-labelled,
as before).

## `nx compile`: content-hash cache for direct builds

```
nx compile build app.nx -o app [-O0|-O2] [--target t] [driver options]
nx compile [--rebuild|--no-cache|--no-defcache] [--cache-dir DIR] obj|lib|asm ...
```

`nx build` caches whole projects and `--separate` caches units, but
a direct driver build recompiled the full transitive import closure
every time (`std:web/web` object: 22.6s / 818MiB measured). `nx
compile` runs the same `nxc-self` driver through a content-addressed
cache (`~/.cache/nix-compile`, `--cache-dir` /
`NIX_COMPILE_CACHE_DIR`). The key covers the entry source and every
transitively imported module (resolved exactly as the frontend
resolves `std:`/`pkg:`/relative imports), mode and options, driver
and launcher bytes, the LLVM backend line, runtime objects and the
bundled libc a link may pull in, and the cross-linker environment
(`NIX_WINDOWS_CC`/`NIX_MACOS_CC`/`NIX_CLANG`/`NIX_LLD`). A hit
prints `cached <source>` to stderr and delivers a byte-identical
artifact (digest-verified; a corrupted entry is rebuilt, never
delivered); a miss prints `compiled <source>`. Anything the cache
cannot prove it covers — unknown options, `--separate`,
`--unit-layout`, an unresolvable import closure, a failed or noisy
compile — falls through to the driver uncached, so diagnostics stay
the driver's own. Unlike the driver, the cache path replaces an
existing output atomically (as `nx build` does). Eviction is LRU
by artifact mtime (touched on hit), capped by
`NIX_COMPILE_CACHE_MAX_BYTES` (default 512 MiB) and
`NIX_COMPILE_CACHE_MAX_ENTRIES` (default 256), overridable with
`--cache-max-bytes`/`--cache-max-entries`; `0` means uncapped and
the just-used entry is never evicted. Proof:
`tests/compile_cache.py`.

On a whole-closure miss, native `-O2` executable builds with at
least four modules in the closure use def-level incremental
codegen (item 22): the driver IR is split into per-define units
plus bucketed globals, unreachable defines are dropped, and each
unit's object is cached in the HMAC-sealed store under
`<cache-dir>/defcache` (the sealed std archive — unchanged std
defines are reused across programs; panic-site/string globals
and SSA numbering are canonicalised so identical defines hash
identically in different programs). A one-line change therefore
re-optimizes only the changed defines; the miss line reports
`defcache <compiled>/<units> units, <sealed> sealed`. Any failure
falls back to the whole-program driver build. Labelled
differences: the binary may differ from a clean driver build
(cross-unit inlining is lost; stdout/exit/panic output is
differential-tested identical), cold builds can be slower than
whole-program O2 for medium programs, and threads/async-seam
programs stay on the driver path. `--no-defcache` (or
`NIX_DEF_CACHE=0`) restores the exact driver binary. Proof:
`tests/item22_defcache.py`.

## Incremental check/test + agent verbs (item 8)

Blood-inspired incremental design, rewritten in Nox style;
syntax and simplicity unchanged, no Blood code copied.

- `nx check` and `nx test` memoise verdicts in a read-tracked
  query cache (`~/.cache/nix-incremental`, `--cache-dir` /
  `NIX_INCREMENTAL_CACHE_DIR`, `--no-cache` / `--rebuild`
  escapes). The key covers every tracked read: the import
  closure (logical path + SHA-256 per module, std and package
  deps included), toolchain fingerprint + LLVM backend line,
  flags/target/tags, lock and dependency digests, and an
  environment digest. A hit requires byte-identical inputs;
  there is no mtime trust. Failures are never cached, so
  diagnostics and test failures always come from a live run.
  A hit prints `cached check` / `PASS <name> (cached)` on
  stderr/stdout; `nx test --json` adds `"cached": true`
  (additive to `nix-test-results/1`). Cache lookup happens
  before staging, so a hit never stages the 225 std modules.
- Entries are HMAC-sealed pairs (`tools/tooling/incremental.py`)
  with the secret outside the cache directory
  (`~/.config/nix/cache-hmac-key`, mode 0600,
  `NIX_CACHE_KEY_FILE` override). Corruption, torn pairs and
  coherently forged artifact+manifest pairs are rejected and
  rebuilt, never replayed; a cache restored from another
  user/machine simply misses. Stores are atomic renames, so
  concurrent builds leave a verified entry. LRU caps share
  the compile-cache policy. Test verdicts assume deterministic
  tests (standard memoised-test assumption): a test reading
  clock/network/external files can replay a PASS; `--no-cache`
  is the escape. No network is used.
- `nx test --changed FILE[,FILE...]` (repeatable) is
  reaching-test selection: only tests whose tracked import
  closure reaches a changed project-relative file (or
  `std/...`) run; others print `SKIP <name> (unaffected)` /
  JSON `"status": "skip"`. Unknown closure always runs.
- Python suites: `make test-cached` (verdict cache on
  identical global inputs: whole tracked tree + driver
  binaries + Python/platform + environment + optional-tool
  fingerprint; any change invalidates all) and
  `make test-affected CHANGED=std/vector.nx` (conservative
  changed-path selection with std closures expanded;
  toolchain changes select all). Both are labelled helpers
  in `tools/test_select.py`; `make test` remains the gate.
- `nx guide [topic]`, `nx map [module]`, `nx show NAME` are
  byte-capped (`--max-bytes`, default 8192) offline agent
  views over `docs/reference/search-index.json` and the std
  import graph. `--self-profile` on `nx compile|check` prints
  a `nix-self-profile/1` JSON timing receipt to stderr.
- Sealed precompiled std archive: **partial, labelled.** The
  existing `--separate` unit cache plus the whole-closure
  compile/check caches kill repeated std-import work on hits;
  a transparent precompiled std archive for cold builds is
  not claimed (see BLOOD-MATRIX.md item-8 status).
  Proof: `tests/incremental.py`, `tests/compile_cache.py`.

## Machine interfaces (Phase 4)

Stable entry points for IDEs and agents. All are offline and
deterministic; exit codes: 0 success, 1 findings/diagnostics/
test failures, 2 usage errors. Consumers must ignore unknown
JSON fields; schema names bump only on breaking changes.

| Interface | Schema | Notes |
|---|---|---|
| `nxc-self check f.nx --diag-json` | `nix-diag/1` JSON Lines | `{schema,file,line,col,char_col,severity,message,span{start,end}}`; line/col 1-based, col is the BYTE column identical to human output, char_col is the Unicode code-point column, span is a 0-based byte-offset point (end==start). Was unversioned without schema/char_col/span. |
| `nx vet/lint --json` | `nix-findings/1` | `{schema,tool,findings[{file,line,col,code,severity,message}]}`. Was a bare list. |
| `nx test --json` | `nix-test-results/1` | `{schema,total,passed,failed,tests[{name,status,exit_code,duration_ms,output}]}`; stdout carries only JSON. New in Phase 4. |
| `docs/reference/search-index.json` | `nix-search-index/1` | `{schema,entries[{name,kind,module,page,level,visibility,signature}]}`; filter level=supported + visibility=public for the supported surface. Was a bare list without level/visibility/signature. Regenerate: `python3 tools/gen_reference.py`. |
| `API_CONTRACTS.md` | generated | N69 coverage counts; regenerate with `python3 tools/gen_api_contracts.py`. Unknown contract fields are printed as unknown. |
| `nx lsp` | LSP, utf-16 positions | hover/definition/completion/rename/diagnostics/formatting; malformed JSON-RPC gets `-32700` and the server keeps serving. Formatting incomplete source returns no edits. |
| `nxc-self ir f.nx` | internal | First line records producer: `; Nox IR producer: nxc 0.122.0 ...`. IR/AST/CFG text formats are internal debugging views with no compatibility guarantee (COMPATIBILITY.md); the documented consumers are tests and the LSP/checker, not external tools. No JSON AST is offered because no documented consumer needs one. |
| `nx fmt` | canonical formatter | Idempotent and token-preserving over the shipped corpus (tests/phase4_tooling.py). Malformed source (unbalanced, missing operand) is a located error with no partial stdout and no partial `-w` rewrite; type errors still format. |
| packages | `nix.toml` + `nix.lock` format 2 | `nx lock --locked` verifies offline; stale/incompatible locks are errors, never silently rewritten. Release build needs no network (verified in a network namespace). |

Agent-task validation (tests/phase4_tooling.py, agent-executed,
not a human study): discover an unfamiliar API from the search
index, add a feature and verify with `nx test --json`, fix a
type error from `--diag-json` alone, refactor with formatter
stability and IR preservation, resume from the STATUS.md
checkpoint. Human clarity review note: diagnostic messages name
the expected/got types and the fix is mechanical from the JSON
alone; the weakest point found was API discovery — identical
method names (`push`, `clone`) require the module field to
disambiguate, which the Phase 4 index now carries with level
and signature. A newcomer study (N09) is still owed.

## `nx derive` (simple derive, item 14)

```
nx derive [--check] [--stats] [-o OUT] file...
```

No language syntax change and no reflection (SEMANTICS
S6.16): a `// derive: eq, hash, clone, debug, json, cli`
comment before a struct/class is expanded by this tool into
ordinary, readable, checked-in Nox in marked
`derive:begin/end` regions of the same file. Regeneration is
byte-idempotent, generated text passes the formatter, and
`--check` fails if a region is stale. JSON uses the
`std/json_codec.nx` field-spec (strict unknown fields,
located field-path errors); CLI uses `std/cli.nx` (nested
fields flatten to `--inner-field`, bool is a flag, Vector
appends, Option is not required). Unsupported field types,
unknown/duplicate derive names, generic/inheriting/enum/
private/recursive types are located errors, never silently
wrong code. Quote/meta/reflection/const-eval VM and general
trait-impl surface are rejected by design. Evidence:
`tests/item14_derive.py` (42 checks), notes
`evidence/item14-derive-notes.md`.

## `c2nix` C-to-Nox transpiler (item 17)

```
python3 tools/c2nix.py INPUT.c [-o OUT.nx] [--report REPORT.json] [--main]
```

Transpiles a defined C subset (exact definition in the tool's
docstring: known system headers, macros, LP64 scalar/struct/union/
enum/typedef/pointer/array types, full statement and expression set
with C promotions emitted as explicit casts, mapped libc incl.
printf family and strtok) to readable, idiomatic Nox — no Nox
syntax change and no C-shaped output. Anything outside the subset
(function pointers, FILE* I/O, scanf, forward goto, bitfields,
long double, local-header includes, unmapped libc) is a located
`file:line:col: unsupported:` error, exit 2, no output written —
never silently wrong code. Every emitted file carries an
`UNSAFE UNTIL CLEANED` banner and the JSON report lists unsafe
sites, pointer arithmetic, UB risks and divergences per file:
pointers lower to raw addresses dereferenced inside `unsafe`,
unsigned arithmetic wraps exactly (`wrapping_*`), signed overflow
traps where C is UB, and `free` is a documented no-op leak.
Differential evidence: `tests/item17_transpiler.py`, 37 corpus
programs byte-exact vs clang plus 8 unsupported rejections;
seed stretch coverage 0/4 files (out-of-subset includes) in
`evidence/item17-seed-coverage.md`. Full notes:
`evidence/transpiler-item17-20261228.md`.
