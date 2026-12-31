# Migration guide — breaking changes 0.39 → 0.122

## 0.122 — Stabilization (no breaking changes)

Must-use Result handling fixed in the read-lock path
(`std/sync.nx`) and in handbook SQL/encoding examples:
programs that were wrongly rejected now compile; no accepted
program changed meaning and the must-use rule itself is
unchanged. The IR buffer grows dynamically (the 16 MiB
"IR buffer exhausted" cap is removed, a widening). Drivers
dlopen libLLVM lazily on first backend use instead of linking
it; `check`/frontend modes never load it. Reference docs
regenerated to all 225 modules. `RELEASE-MANIFEST.json`
regenerated for the current tree (Phase 1); verify the
sidecar hash before building, as before.

## 0.121 — Explicit wrapping arithmetic (additive)

`wrapping_*` operations added (SEMANTICS S3.7); ordinary
arithmetic remains checked and traps on overflow exactly as
before. No accepted program changed meaning.

## 0.120 — Performance optimization (no breaking changes)

Hot-path internals only (JSON/string/base64, channel ring,
quantum clock, HTTP reactor bookkeeping); language, async
API and semantics unchanged.

## 0.119 — Concurrency performance (no breaking changes)

Scheduler/channel internals only; async API and semantics
unchanged.

## 0.116 — Single-process web mode (additive, one rejection)

`config.workers=0` now explicitly selects single-process
serving in `web_serve_supervised` (no supervisor, no
recycle — `max_requests_per_worker` ignored — reuseport
forced off; a handler panic exits the process, no restart).
Previously `workers=0` with the default recycle limit
silently ran as a supervised single worker, so an
application that set 0 expecting in-process serving changes
behaviour: it now really is one process. Background work
gated on `web_is_worker()` must also start when
`config.workers==0`. `workers=1` with recycle and
`workers>=2` are unchanged. Negative `workers`, previously
clamped/served depending on the recycle setting, is now
rejected with -22 (EINVAL) from both
`web_serve_supervised` and `WebServer.serve()`. Locks
regenerate via `make relock`.

## 0.115 — Concurrency (additive, one default change)

New async API: async_set_workers/async_workers,
async_set_preemption/async_preemption_enabled, scheduler
counters. Default workers=1 keeps 0.78 FIFO order.
Behaviour change: preemption is ON by default (10 ms
quantum) — a long CPU task may now be switched out at
generated-code points so timers/tickers/join timeouts run;
code relying on a hog starving others (or on SIGURG being
free) should set NX_ASYNC_PREEMPT=0 or
async_set_preemption(false,10). Stripped binaries get no
preemption (labelled). With workers>1 tasks may migrate:
shared state must be Sync (already checked), plain shared
statics are outside the proof. Mutex/RwLock owner checks
now use task identity inside fibers (previously thread
identity, which broke under migration). No source breakage
expected.

## 0.114 — Jobs queue (additive)

New std/web/jobs.nx WebJobQueue and sqlite busy-timeout
seam; see WEB.md. No source breakage expected.

## 0.113 — Flip-Rust backend (mostly additive)

New String primitives: append_from(source,lo,hi),
take(), adopt_from(source), append_slice, append_raw
(trusted count), append_i64/append_u64, find_owned,
find_byte_from/find_byte_range, load_u32be;
Vector<unsigned char>.extend_from. append_owned into an
empty String now adopts the source buffer (same bytes,
capacity preserved). PyHeaders storage is blob+spans:
header values with embedded NULs now survive (previously
truncated by legacy arena strings); name_at/value_at keep
legacy text returns. web_parse_request consumes the
buffer and returns the pipelined tail in ctx.leftover
(internal; server/httptest/TLS callers updated). Response
framing no longer mutates response_headers in the common
case (handler-set Server/Connection keeps old replace
semantics). SQLite prepared statements are cached per
connection; DDL invalidates. Hosted -O2 executables are
dead-stripped (internalize+globaldce): unreferenced
functions/globals may not appear in the binary symbol
table; library/object/freestanding builds unchanged.
Profiler tables allocate lazily on first use. No source
breakage expected.

## 0.110 — Full profiler (additive)

New `std/profile.nx` API, `nx profile` CLI, `NIX_PROFILE`
env autostart and additional `/debug/pprof/` endpoints
(heap/allocs/block/mutex/flamegraph/symbol plus
`?format=proto|folded`). The 0.91 endpoints keep their
shapes; `profile` still defaults to text (pass
`?format=proto` for Go tooling). CPU samples now accumulate
across start/stop cycles and the text dump adds merged
folded stacks. No API or semantics change; profiler off by
default. PROFILE.md is the contract.

## 0.109 — BUILDING.md + README quickstart (additive)

New BUILDING.md and README Quickstart documenting the exact
build chain. No API or semantics change.

## 0.108 — Formal verification compiler tranche (additive)

New formal models (formal/core_semantics.smt2,
formal/branch_join.smt2), tools/translation_validate.py and
tests/formal_compiler.py. No API or semantics change.

## 0.107 — Guard budget relief (additive)

Resource limits raised x4 (see LANGUAGE.md Limits);
programs previously rejected only by a budget may now
compile. No API or semantics change.

## 0.106 — Nui GPU renderer (additive)

New opt-in std/nui/gpu.nx (import explicitly, link -lGL):
nui_gpu_open/present/readback/swap/renderer, pixel-diff
helpers. No API break; software presenter unchanged.

## 0.105 — Nui OS depth (additive)

New std/nui/osdepth.nx and X11 OS functions
(nui_clipboard_set_os/get_os, nui_dnd_*, nui_ime_*,
nui_a11y_*_os, nui_os_announce). ClientMessage events that
are XDND no longer close the window. No API break.

## 0.104 — Nui real glyphs (additive, one test-visible change)

Arabic/Persian text and emoji now render real glyphs in
Nui; shaping includes lam-alef ligatures, so
nui_arabic_shape("سلام") returns 3 glyphs (9 bytes), not 4.
draw_text/text_width shape and bidi-order RTL text
automatically. No API break.

## 0.103 — restored website design (additive, no source break)

Website design restored to the owner's original HTML;
numbers updated (1.093x C bench, 11,970 gates at 0.102).
No language or stdlib change. Locks regenerate via
`make relock` for the version bump.

## 0.102 — formal ownership model (additive, no source break)

New `formal/` SMT-LIB model of the ownership core
(SEMANTICS S6.20) with z3-checked theorems,
`tools/formal_check.py`, and `tests/formal_ownership.py`
in `make test` (proof check skips labelled without z3;
install user-locally: `pip install --user z3-solver`).
No language or stdlib change. Locks regenerate via
`make relock` for the version bump.

## 0.101 — remaining C things (additive, no source break)

New frontend forms (asm_i64/asm_i32/asm_void, ptr_to_int/
ptr_is_null/ptr_byte_offset/int_to_ptr, label/goto,
select_type, wider atomics), std/cinterop.nx, signed
bitfield helpers, nx cheader. Reserved names added:
asm_i64/asm_i32/asm_void/ptr_byte_offset/ptr_to_int/
ptr_is_null/int_to_ptr/select_type/goto/atomic_fetch_and/
or/xor — user functions with those names now reject.
Seed rejects the new forms (S9). Locks regenerate via
make relock.

## 0.100 — website/docs (additive, no source break)

No language or stdlib change. Website/tutorial/handbook
brought to the 0.99 Go-parity state; docs gate now checks
tutorial examples and website badge/limits. Locks regenerate
via `make relock` for the version bump.

## 0.99 — ecosystem proof (additive, no source break)

New: `examples/ecosystem/` (Go + Nox twins of one API),
ECOSYSTEM.md, handbook ch35, `tests/ecosystem.py` in
`make test` (Go half skips labelled without a toolchain).
No language or stdlib change; locks regenerate via
`make relock` for the version bump.

## 0.98 — tooling (additive, no source break)

New: `nx vet`, `nx proxy` / `nx proxy-serve` (+ `NXPROXY`,
`nx install --proxy`), `//nix:build` build constraints with
`--tags`, `nx build --all-targets` / `--target X --exe`, and
`nx fmt` gofmt flags/depth, TOOLING.md, handbook ch34.
Formatter note: contiguous single-line imports are now sorted
by path, so `nx fmt -w` may reorder an import block once;
token stream is otherwise preserved. Build-constraint files
are selected per target; importing an excluded file is a
compile error. Locks regenerate via `make relock`.

## 0.97 — testing (additive, no source break)

New: `std/testing.nx` facade over `std/testing_core.nx`,
`std/testing_bench.nx`, `std/fuzz.nx`, `std/coverage.nx`,
plus `std/httptest.nx`, TESTING.md, handbook ch33,
`tools/coverage.py` behind `nx cover`. Go-shaped
runner/benchmark/fuzz/coverage/httptest surface; seam
gains `nx2_alloc_count`/`nx2_alloc_bytes` (weak
allocator interposition on Linux/glibc forwarding via
dlsym RTLD_NEXT, -1 labelled unavailable on
Windows/macOS/musl). Error codes
4201-4203 (fuzz), 4301-4302 (httptest). Locks
regenerate via `make relock`.

## 0.96 — observability (additive, one removal)

New: `std/slog.nx`, `std/slog_attr.nx`, `std/metrics.nx`,
`std/trace.nx`, `std/trace_propagation.nx`,
`std/trace_otlp.nx`, `std/health.nx`,
`std/observability.nx`, OBSERVABILITY.md, handbook ch32.
Go-shaped slog/Prometheus/OpenTelemetry/health surface;
web `WebApp` gains opt-in observability flags (default
off). Error codes 3801 (slog), 3901-3905 (metrics),
4001-4002 (trace/OTLP), 4101 (health). Removal: the
deprecated `std:py/` import alias (and relative paths
canonicalizing under `std/py/`) is rejected in the frontend
and the `nx` launcher; rename imports to `std:nx/` /
`std/nx/`. Locks regenerate via `make relock`.

## 0.95 — crypto/tls + ACME (additive, no source break)

New: `std/tls.nx`, `std/tls_acme.nx`, TLS.md, handbook
ch31. Go-shaped TLS config/cert-store/session surface and
ACME client over the existing OpenSSL seam (new seam
calls are additive; `PySslContext`/`PyTlsSocket` gain
methods, `PySocket`/`PySslContext` gain borrowed views).
Error codes 3601-3603 (tls), 3701-3704 (acme). ACME
challenge ports default 80/443, configurable for local
fake-server testing only. The deprecated `std:py/` alias
is extended one release and removed after 0.95. Locks
regenerate via `make relock`.

## 0.94 — encoding (additive, no source break)

New: `std:encoding` facade over `std/encoding_json.nx`,
`std/encoding_gob.nx`, `std/encoding_gob_decode.nx`,
`std/encoding_text.nx`, `std/encoding_multipart.nx`,
`std/encoding_ascii.nx`, ENCODING.md, handbook ch30.
Go-shaped JSON streaming/schema, gob/binary, CSV/XML/
multipart and ASCII encodings over explicit value trees
(no reflection). Error codes 3001 (JSON encode), 3101–
3103 (gob/binary), 3201–3204 (CSV), 3301
(quoted-printable), 3401–3404 (XML), 3501–3503
(multipart). Existing Python-shaped `std:nx/json`,
`std:nx/csv`, `std:nx/xml`, `std:nx/base64` are unchanged.
The deprecated `std:py/` alias is extended one release
and removed after 0.94. Locks regenerate via
`make relock`.

## 0.93 — database/sql (additive, no source break)

New: `std:sql`, `std:sql_types`, `std:sql_conn`,
`std:sql_migrate`, DATABASE.md, handbook ch29. Unified
pool/Tx/Stmt/migrations over PostgreSQL/MySQL/SQLite;
unified `?` placeholders (PostgreSQL `$n` still accepted),
typed `SqlValue` arguments, error codes 2000-2010
(DATABASE.md). `PgRows` gains `col_types` (type OIDs);
`PgClient` gains named prepared statements. SQLite
`:memory:` pools force `max_open=1`. The deprecated
`std:py/` alias is extended one release and removed
after 0.93. Locks regenerate via `make relock`.

## 0.92 — context/concurrency (additive, no source break)

New: `std/context.nx`, `std/context_async.nx`,
`std/errgroup.nx`, `std/thread_job.nx`, `std/sync_go.nx`,
`--race` driver flag, `tools/race_report.py`, RACE.md.
Web: handlers gain `ctx.ctx()` request context (deadline
from `app.request_timeout_ms`, default none) cancelled on
dispatch return; middleware may add values via
`ctx.set_ctx_value`. Clients gain ctx forms returning err
1004 (cancelled) / 1005 (deadline); discard a client after
a ctx error instead of pooling it. `--race` requires the
native/system link (bundled libc link rejects it, labelled)
and a TSan runtime at run time. The deprecated `std:py/`
alias is extended one release and removed after 0.92.
Locks regenerate via `make relock`.

## 0.91 — net/http depth (behavior change, no source break)

New: `std:web/http_depth` (TLS ALPN h2 + HTTP/1.1
fallback), `WebServerConfig` timeout fields
(`read_header_timeout_ms` 10s, `read_timeout_ms` 10s,
`write_timeout_ms` 30s, `shutdown_timeout_ms` 5s; 0
disables), middleware (`app.use(id)` +
`handle_middleware_before/after`), pprof endpoints behind
`app.pprof_enabled`, `ctx.protocol`/`started_ms`/items,
ALPN on the ssl context/socket. Behavior changes to note:
read/header deadlines now run from the first byte and
never slide on partial data (previously each partial chunk
extended the read deadline); header/read expiry answers
408 before closing; SIGINT/SIGTERM drains in-flight work
for `shutdown_timeout_ms` instead of closing connections
immediately (idle and WebSocket connections still close at
once); `web_serve_*` moved to `std/web/supervisor.nx`
(import `std:web/web` as before; direct `std:web/server`
importers must add the supervisor import). The deprecated
`std:py/` alias is extended one release and removed after
0.91. Locks regenerate via `make relock`.

## 0.90 — std/py renamed to std/nx (deprecated alias)

Rename imports: `import "std:py/json";` becomes
`import "std:nx/json";` (relative form `std/nx/json.nx`). The
old `std:py/` spelling — and a relative path canonicalizing
under `std/py/` — still works in 0.90 as a deprecated alias: it
resolves to `std/nx/`, prints one warning per importing
file/spelling on stderr, and emits identical IR. The alias is
removed after 0.91 (extended one release in 0.91), so update imports now; a mechanical
`std:py/` -> `std:nx/` and `std/py/` -> `std/nx/` replacement is
the whole migration. The host seam is now `std/nx_host.c` /
`std/nx_host/` (build object `std/nx_host.o`); scripts naming
`std/py_host.o` must update. Module/function names unchanged.
Locks regenerate via `make relock`.

## 0.89 — List/dict literals and indexing (no breaking changes)

`[1, 2, 3]` is `Vector<long long>`, `{"a": 1}` is
`HashMap<string,long long>`, with types inferred from the
first element or the expected type; empty literals need an
annotation (`let xs:Vector<int> = [];`), mixed types are a
compile error, and `xs[i]`/`m[k]` read and write (negative
vector indices wrap, missing dict keys panic; `get` remains
the `Option` form). The old `Vector<T>()` + `push` /
`HashMap<K,V>()` + `put` forms are unchanged and emit the
same IR as the canonical let-bound literal. Import
`std/vector.nx` / `std/hashmap.nx` as before. Frontend-only:
the C seed rejects literals (SEMANTICS S6.13/S9). Locks
regenerate via `make relock`. No source changes required.

## 0.88 — Bundled libc headers/stubs (behavior change, no source break)

Cross `nxc build` now links against bundled stub libraries by
default for aarch64/armv7/riscv64/windows/macos/macos-arm64:
no cross sysroot, mingw installation or Apple SDK is needed,
but `clang` and `ld.lld` must be on PATH (or `$NIX_CLANG`/
`$NIX_LLD`). macOS no longer requires `NIX_MACOS_CC` by
default and Windows no longer requires a mingw driver;
setting those variables, or `--libc system`, restores the
legacy external-driver path (macOS system mode still requires
`NIX_MACOS_CC`). New `--libc glibc|musl|mingw|libsystem|
system` flag; native x86_64 Linux keeps the legacy `cc` path
unless `--libc glibc|musl` is given. Runtime seams are
cross-compiled from source against the bundled headers.
Generated stubs live in `libc/cache/` (or `$NIX_LIBC_CACHE`).
glibc binaries reference the oldest symbol versions and run
on older glibc. Locks regenerate via `make relock`. No source
changes required. See `libc/README.md`.

## 0.87 — Website/docs/handbook (no breaking changes)

Docs, website and version strings only. `website/` now ships
in-tree; `tools/gen_reference.py` regenerates the API reference.
Locks regenerate with the new `locked_by` via `make relock`.
No source changes required.

## 0.86 — Optimization (no breaking changes)

New opt-in `--cpu generic|x86-64-v2|x86-64-v3|x86-64-v4` on
both drivers; the default remains `generic`, so existing build
commands produce the same class of binary. A binary built with
a higher level requires that CPU level at runtime. New frontend
builtin method `extend_bytes(text,n)` on
`Vector<unsigned char>`; existing code is unaffected. Checked
arithmetic, ownership and panic semantics unchanged.

## 0.85 — Structure refactor (no breaking changes)

Files split behind their existing public paths (facades);
imports, commands and APIs unchanged. Locks regenerate with the
new `locked_by` via `make relock`.

## 0.84 — Debugger/LSP depth (no breaking changes)

`-g` IR gains variable debug metadata; non-`-g` IR is unchanged.
LSP capabilities expand; existing methods keep their shapes
(diagnostics ranges now span the offending token, definition
ranges are exact). No source changes required.

## 0.83 — Native CI prep (no breaking changes)

New: `.github/workflows/ci.yml` + `release.yml` +
`dependabot.yml`, README badge placeholders (`OWNER/REPO`),
CONTRIBUTING.md owner enable steps, `tests/ci.py`. No language,
library or tool behaviour change; existing locks regenerate with
the new `locked_by` via `make relock`. The workflows have not run
anywhere yet: enabling them needs the owner to create the
repository and push (CONTRIBUTING.md); native Windows/macOS
execution is still owed and the Windows/macOS CI jobs are
experimental `continue-on-error` attempts until first green.

## 0.82 — Package registry (no breaking changes)

New: local registry server/client, signed envelopes, resolver,
yank, cache, mirrors, generated docs (PACKAGES.md). Manifest
`description` is optional; prerelease versions/constraints are
accepted everywhere versions were (build metadata `+...` is
rejected). Format-2 locks gain an optional per-package `registry`
record only for registry-installed packages; existing path-only
locks regenerate with the new `locked_by` via `make relock`.
`nx install` writes `vendor/<name>/` plus a tool-generated
`.nx-registry.json` sidecar per package — do not edit sidecars.
No public registry/domain yet; nothing to migrate to.

## 0.81 — Completeness (no breaking changes)

Aggregate struct-by-value library/extern signatures previously
rejected now compile with C ABI coercion; no source changes needed.
New modules: `std:web/http2`, `std:web/protobuf`, `std:web/grpc`,
`std:web/mysql`.

Every known breaking change in the bootstrap line, newest first,
with the fix. If you hit a break not listed here, that is a bug
against the compatibility policy (COMPATIBILITY.md).

## 0.80 — Panic UX (breaking: exit code and stderr)

Checked-operation failures, `assert`, `panic`, and
`unreachable` now print `panic: <reason>[: <message>]` with
source `file:line:col`, function, optional fiber task line,
and a symbolized backtrace (`NIX_BACKTRACE=0/1/full`) to
stderr, then exit **101** — previously a bare SIGILL (shell
exit 132) with no message. Scripts/supervisors matching on
132/SIGILL must match on 101 instead; the std/web supervisor
already logs the panic and restarts the worker. Still no
unwinding: destructors/`defer`/`atexit` do not run (stdio is
flushed). New reserved names: `panic`, `assert`,
`unreachable` (rename user bindings/functions/methods with
those names), and extern declarations of `getenv`, `_Exit`,
`_exit`, `backtrace`, `nix_panic_handler`,
`nx2_panic_task_id`, `nx2_panic_task_name` are reserved
runtime symbols. `nix_panic_handler` is the documented hook
name (exact signature, LANGUAGE.md); freestanding programs
with no hook still halt on a bare trap. The C seed mirrors
the format and statements (f-string messages frontend-only).

## 0.79 — Send/Sync proof (breaking only at racy boundaries)

New: `Send`/`Sync` marker traits auto-derived for
structs/classes/enums/generics/closures/channels, `T: Send` /
`T: Sync` bounds, `closure [mut|once] [send] [sync] Name(...);`
markers, `unsafe impl Send/Sync for Type;` /
`impl<T> !Send for Rc<T>;`, `--audit-send-sync`, lint L011, and
`std/sync.nx` (`Mutex`, `RwLock`, `AtomicLong`, `AtomicBool`,
`Arc`, `Rc`, `Cell`, `RefCell`, `Local`, `RawPtr`,
`assert_send`/`assert_sync`). The only behavior change is
rejecting previously accepted racy boundary crossings:

- A legacy `string` (or a struct/closure/channel payload
  containing one) sent to a fiber, channel or thread is now a
  compile error naming the field/capture. Fix: use owned
  `String` (`String.from(text)`), or keep the value local.
- An unmarked named closure type used where `Send`/`Sync` is
  required (spawn job, channel payload, `T: Send` bound) is
  rejected. Fix: declare `closure once send Name(...);` — the
  captures are then checked at erasure.
- `AsyncChannel<T>`/`WebChannel<T>`/`PyQueue<T>` payloads and
  `async_select<T>` now require `T: Send` at send/recv/select.
  Fix: payloads that were single-thread types (`Rc`, `Local`,
  `string` views) must become `Arc`/`Mutex`/`String` or stay
  local. Constructing the channel locally is still legal.
- `interface Send {}` / `interface Sync {}` are now duplicate
  declarations (the names are reserved marker traits). Rename
  user interfaces with those names.
- Positive marker impls without `unsafe` are rejected; write
  `unsafe impl ...` and audit with `--audit-send-sync`.

Existing programs that do not cross a thread/fiber/channel
boundary with a non-`Send` type are unaffected; IR parity vs
0.78 for existing examples/std is a gate item. Send/Sync is
frontend-only (seed rejects the syntax, SEMANTICS S6.12/S9).
The seed binding guard was raised (resource limit only).

## 0.78 — Async fibers (mostly not breaking)

Additions: `std/async.nx` (tasks/channels/select/scopes/fd
await on closure-once jobs) and the unsafe `addr_of(place)`
intrinsic. Narrow break: `addr_of` is now a reserved name; a
user function or variable named `addr_of` must be renamed.
Async is frontend-only and Linux-only in the seam (Windows/
macOS -ENOSYS, SEMANTICS S6.11/S9). Existing programs without
`addr_of` are unaffected; IR parity vs 0.77 is a gate item.

## 0.77 — Closures (mostly not breaking)

Additions: named erased closure types (`closure`/`closure mut`/
`closure once`), inferred environment literals with explicit
`copy`/`move`/`borrow`/`borrow_mut`/`rec` captures, direct call
`f(args)` and `invoke(f,args)` for closures, implicit ownership
transfer when passing/returning/storing closure values, resource
(closure) fields in structs, and assignment replacement for
closure variables/fields (old value cleaned up exactly once).
Narrow breaks: `closure` is now a reserved word and `__nx_` names
are reserved; a variable named `closure` must be renamed. Closures
are frontend-only (seed rejects them, SEMANTICS S9). Existing
programs without closure syntax emit identical IR (spot-checked
against 0.76 examples; full parity is a gate item).

## 0.76 — Python print/string/list (mostly not breaking)

Additions: Python-style `print` (variadic, `sep`/`end`/`file`/
`flush`), f-strings `f"..."` (plain strings never interpolate),
Python `String`/`Vector` method sets, legacy `str_*` wrappers,
string ordered comparison, record ordered comparison operators.
Behavior notes / narrow breaks: the extern names `fputs`,
`fprintf`, `fflush`, `snprintf`, `stdout`, `stderr`, `memset` are
now reserved (declaring them as user externs is rejected);
`clone()`/`copy()` on a vector of move-only elements is rejected
at the call site instead of risking a double free; the seed
rejects f-strings (frontend-only, SEMANTICS S9) while mirroring
`print`. Existing single-argument `print(x)` IR is unchanged
(parity vs 0.75, examples+std).

## 0.75 — senior refactor review (not breaking)

No language/API breakage. Internal frontend helpers extracted
(definition_*/statement_*/primary_number); generated IR for
user programs is unchanged (parity vs 0.74, 83 files, 0 diffs).
Lint L009 allowlist is empty: user code over the 120-line
function cap still warns exactly as before.

## 0.74 — hardening (not breaking)

No language/API breakage. Behavior notes: Windows tier-2
socket/threading/fs seam now implemented (ssl/sqlite/
compression/subprocess still err 38); macOS seam errno values
normalized to canonical numbering and lzma returns err 38
there; Makefile LLVM selection order 19.1 -> 17 -> 20.1
(override LLVM_VERSION/LLVM_LIB); lint L010 warns on
trusted-length primitives in user code; `make relock`
regenerates locks/pins after a version bump.

## 0.69 — stdlib tier 3 (not breaking)

New `std/py/` modules only; seam programs additionally link
`-lbz2 -llzma` (install libbz2/liblzma dev files where tier 2
seam programs are built). No language or API breakage.

## 0.68 — backend framework (not breaking)

Module cap raised 32 -> 64 (accepts more; adversarial chain
test now 70). `std/web/` added, frontend-only.

## 0.67 — stdlib tier 2 (not breaking)

25 system/network modules added under `std/py/` (socket, ssl,
http_client, http_server, urllib_request, subprocess, threading,
queue, logging, argparse, configparser, sqlite3, zipfile,
tarfile, gzip, zlib, shutil, glob, fnmatch, tempfile, uuid,
secrets, hmac, smtplib, ftplib). No existing API changed.
Programs using a seam module additionally link
`std/py_host.o -lssl -lsqlite3 -lz -pthread` (the driver does
this automatically); building them needs OpenSSL, sqlite3 and
zlib development libraries. Tier-1-only programs are unaffected.
See STDLIB.md for subsets, divergences and platform labels
(Windows ENOSYS stubs, macOS SSL unavailable).

## 0.66 — Nui module split (not breaking)

`std/nui/nui.nx` is now a facade over layered modules
(core/basics/overlays/inputs/navigation/data/charts/code/
planning/chrome/conversation/devtools/creative). The import
path and `Nui` API are unchanged; layer class names
(`NuiCore` … `NuiCreative`) are new but not required by user
code. See STYLE.md.

## 0.65 — UI library renamed CUI → Nui (breaking)

The pure-Nox UI library shipped as CUI in 0.63/0.64 is renamed
**Nui** in 0.65. Fix: `import "std:cui/cui"` →
`import "std:nui/nui"` (tree-root form `std/cui/cui.nx` →
`std/nui/nui.nx`), type `Cui` → `Nui` (and `CuiInput` →
`NuiInput`, `CuiRect` → `NuiRect`, etc.), every `cui_` prefix
→ `nui_` (`cui_input_idle` → `nui_input_idle`, `cui_key_tab` →
`nui_key_tab`, `cui_icon_check` → `nui_icon_check`), examples
`projects/cui-*` → `projects/nui-*`, doc `CUI.md` → `NUI.md`.
No semantics or rendering change; attribution to
yappologistic/CUI (MIT), whose design Nui ports, is unchanged.
A mechanical `s/cui_/nui_/g; s/Cui/Nui/g` over app sources is
the whole migration.

## 0.63/0.64 — pure-Nox UI library added; no breaking change

`std/cui/*.nx` (renamed `std/nui/` in 0.65, above) adds the
immediate-mode UI library; frontend-only (seed S9), X11 seam
externs only. Nothing previously valid changes meaning.

## 0.62 — Python-named stdlib tier 1; no breaking change

`std/py/*.nx` adds Python-named modules (STDLIB.md). `std:`
imports now accept subdirectories and underscores
(`std:py/json`, `std:string_ops`); previously invalid names are
accepted, nothing previously valid changes meaning.
`Result.take/take_err` and `Vector.clone` (copyable elements)
added to std. Py modules are hosted-only and frontend-only.

## 0.61 — owned `String` added; no breaking change

`std/string.nx` adds the move-only length-carrying `String` type
(SEMANTICS S6.9). Existing `string` programs compile unchanged
with identical IR. To fix text-heavy loops, replace repeated
`concat`/`s[j]` with `String` append/`byte_at`; convert back with
`to_string()` once at a boundary (traps on embedded NUL).
`String` is frontend-only; the C seed subset does not include it.

## 0.58 — plain `char` signedness on macos-arm64

`char` is now unsigned on `macos-arm64` (matching the AAPCS64
platform ABI) and remains signed on x86-64 targets. Code that relied
on signed `char` arithmetic on macos-arm64 must use `signed char`
explicitly. Fix: audit `char` arithmetic; prefer fixed-width types.

## 0.58 — freestanding rejected for windows/macos

`--freestanding` with `--target windows|macos|macos-arm64` is now
rejected with a located diagnostic instead of emitting an object
with no valid startup contract. Fix: use hosted library mode for
those targets.

## 0.56 — lock format 2; `compiler =` bounds enforced

Format-1 `nix.lock` files are rejected by `nx lock --locked`.
Fix: run `nx lock` once to regenerate (records `locked_by`, origin,
constraints, content SHA-256). `[package] compiler = "..."` is now
checked on every command including `lock`, and `targets = "..."` on
check/build/run/test. Fix: widen the constraint or upgrade the
compiler; the diagnostic names both versions.

## 0.53 — collection storage names reserved

`storage_remove`, `shift_remove` and `swap` became reserved;
defining them is rejected. Fix: rename your functions. Copy-out
accessors (`at`/`get`/`unwrap`/`HashMap.remove`) on move-only
elements are rejected; use `pop`/`swap_remove`/`remove`/`take` to
transfer ownership out.

## 0.51 — aggregate library ABI rejection

Struct-by-value parameters/results at the C library boundary whose
shape does not match the C aggregate ABI (packed, fields sharing an
eightbyte, nested records, classes, >16 bytes; all aggregates on
non-x86-64) previously miscompiled silently and are now rejected in
library mode with a located diagnostic. Fix: pass scalar fields, an
eightbyte-aligned struct, or a pointer; executable and `--separate`
builds are unaffected. Also in 0.51: RISC-V objects became
double-float (lp64d) — relink against an lp64d sysroot.

## 0.50 — semantics pinned; checked casts normative

SEMANTICS.md made the probed behaviour normative: no implicit
conversions, checked casts trap out of range, `<<` wraps as a
bit-pattern shift (count range-checked), `alloc(0)` traps. The
frontend additionally began accepting enum→int casts and `0x`/`0b`
literals (the seed already did) — an accept-side widening, not a
break.

## 0.48 — upgrade break; trusted-length names reserved (permanent)

A 0.47-or-earlier driver/`nxir` cannot upgrade to 0.48+: the
compiler source uses `text_byte`/`text_part`/`text_join`, which
older compilers reject, and the names are reserved in 0.48+ so no
shim is possible. Fix: build 0.48+ fresh from the C seed once
(`make test` from the extracted tree); upgrade and recovery work
from 0.48 onward. Defining the three names in your code is rejected
from 0.48 on. Over-stating a trusted length is a contract violation
that can read adjacent memory.

## 0.46 — combined source cap raised (widening)

Frontend combined-source cap rose from 256 KiB to 1 MiB. Not a
break; listed because metadata files (manifest/lock/inventory)
remain capped at 256 KiB.

## 0.45 — implicit slice shortening (accept-side widening)

A slice view proven dead at an owner conflict is now ended
implicitly, exactly as explicit `end_view` would. Programs that
were rejected may now compile; no accepted program changed meaning.
Loop bodies never shorten.

## 0.44 — vector growth policy

`Vector` growth changed to minimum capacity 8, then tripling
(up to ~3x capacity waste). Observable only through `capacity()`
and memory use. `reserve(v, total)` added for exact sizing.

## 0.43 — accumulator recursion reassociation

Eligible integer self-recursion compiles to a loop; checked
arithmetic is preserved at every step, but an overflowing
accumulation may trap at a different step than naive recursion.
Representable results are exact.

## 0.40 — loop exposure rejected (soundness fix)

Taking a raw address of an owner inside a loop and borrowing,
moving or dropping it on a later iteration is rejected (it was
accepted unsoundly in 0.39). Fix: scope the address with
`unsafe scoped`, or restructure so the borrow cannot cross the back
edge. The diagnostic names the repair.
