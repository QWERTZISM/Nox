# Continuous fuzzing and release discipline

Status: process specification for the local 0.122 tree (driver
0.122.0). Local only; nothing here claims a hosted CI system,
external users, native Windows/macOS execution, or a stable/1.0
release. Companion plan:
`~/workspace/analysis/Nox-fuzzing-testing-formal-verification-plan.md`
(Phase 13). Honest label until the exit gates below have a long
history: **strongly tested, formally modelled in core areas,
translation-validated for a subset, not a fully verified compiler**.

## Principles

1. A skip is never a pass. Every run records pass/fail/skip with the
   reason (missing z3, qemu, sysroot, sqlite headers, native host…).
2. Deterministic first: every campaign is reproducible from
   (tree hash or source-zip SHA-256, compiler version, LLVM version,
   seed, corpus hash, command line). Wall-clock budgets are a cap,
   never the definition of coverage.
3. The compiler must never crash, hang, exhaust memory without a
   controlled diagnostic, emit invalid LLVM IR, miscompile silently,
   or accept unsafe code outside explicit `unsafe`. Hostile input to
   runtime/stdlib parsers must fail closed with `Result`/`Option`
   errors — panic (exit 101) is for programmer error only.
4. Checked semantics stay on: overflow/bounds panic, must-use
   `Result`, generic x86-64/SSE2 default (no AVX2/FMA default).
   A faster unchecked/wrapping comparison is labelled, never mixed
   into a checked number.
5. One heavy measurement at a time on the shared machine; anything
   measured under contention is labelled contention, with load
   average recorded. Parallelism ≤ 2 for campaigns.

## Cadence

### Per change (smoke, target ≤ 10 min)

- Short deterministic fuzz seeds: the groupD smoke script
  (`~/workspace/formal-campaign/groupD/fuzz_smoke.py`, seeds fixed in
  the script) — compiler crash fuzz on mutated/truncated programs,
  HTTP request-parser framing mutations, JSON/text round-trip
  properties. Any crash, hang (per-input timeout), or
  seed/self-host accept-reject disagreement fails the change.
- Targeted suites for the touched area (exact counts recorded),
  plus `tests/must_use_result.py` and `tests/panic.py` when the
  frontend or semantics change.
- Library smoke if stdlib/compiler changed: Nui, sklearn,
  NumPy/Matplotlib, Microdot compile+behaviour (not compile-only).

### Nightly (target 2–6 CPU-hours, local machine permitting)

- Compiler crash fuzzing: lexer/parser/semantic mutation corpora,
  subprocess isolation per batch, timeout + RSS cap per input,
  ASan/UBSan seed build where available.
- Seed vs self-hosted differential on the retained corpus:
  accept/reject, diagnostic class, exit code, stdout/stderr,
  panic class/location, cleanup order; `-O0` vs `-O2` behaviour.
- Parser/protocol fuzz: JSON/XML/TOML/CBOR, HTTP framing
  (duplicate Content-Length, CL+TE, duplicate TE, non-`chunked` TE,
  space-before-colon, control bytes), WebSocket frames, Redis RESP,
  SQL wire shapes against fake servers, Unicode/UTF-8 edges, regex
  linearity, compression/image header truncation.
- Formal checks: z3 models in `formal/` (ownership, Send/Sync,
  branch join, core semantics, group borrowing) including negative
  controls — mutants must fail.
- Sanitizer subset: ASan/UBSan on seed + bridge, TSan concurrency
  corpus. Sanitizer findings are failures, not warnings.

### Weekly (long campaign)

- ≥ 24 CPU-hours equivalent across compiler, parsers, runtime and
  backend, or the largest campaign the shared machine allows with
  the shortfall labelled — never silently relabelled as met.
- Whole-program soak: web/backend load with RSS/fd plateau,
  worker-recycle drain, slow/abrupt clients, queue lease reclaim,
  database pool exhaustion (SQLite live; PostgreSQL/MySQL live only
  when server binaries exist, else explicit SKIP).
- Platform matrix: Linux x86-64 full gates; aarch64/armv7/riscv64
  cross-link + qemu-user execution vs x86-64 golden; Windows PE
  link + Wine execution labelled Wine, never native; macOS
  object/link labelled compile/link-only, never native.
- Performance regression subset vs recorded baselines (same inputs,
  checksums first, interleaved medians): > 5% geomean or > 10% on a
  key row requires explanation or fix before release.
- Corpus maintenance: minimisation (delta debugging preserving
  failure class), deduplication by failure signature, coverage
  review, retirement of inputs that no longer add coverage.

## Corpus rules

- Layout: one directory per target; seed corpus (hand-written,
  grammar-aware), retained regression corpus (every fixed bug's
  minimized reproducer), and campaign corpus (coverage-adding
  inputs). `std/fuzz.nx` corpus entries are hex-encoded, named by
  FNV-1a hash of content — diffable and NUL-safe.
- Every corpus entry carries provenance: seed, generator/mutator,
  date found, failure class, linked fix and regression test.
- Corpus hash is recorded in every campaign report; a changed
  corpus with unchanged results is still a new result.
- Dictionaries per parser (HTTP header names, JSON tokens, SQL
  keywords…) are versioned with the corpus.
- No secret, credential, or user data in any corpus entry, ever.

## Bug lifecycle

1. **Capture**: minimized reproducer + exact command, seed, tree
   hash, compiler/LLVM versions, failure class (crash, hang, OOM
   without diagnostic, invalid IR, miscompile, accept-unsafe,
   parser bypass, race, leak).
2. **Triage**: severity by class — silent miscompile and
   accept-unsafe outrank crash; parser security bypass (smuggling,
   SQL interpolation, XSS escape hole) outranks wrong error code.
3. **Fix**: smallest change that closes the class, not only the
   input. If a language rule changed, update SEMANTICS.md, the
   formal model, and the differential oracle in the same tranche.
4. **Regress**: minimized input joins the retained corpus and a
   named test asserts the fixed behaviour (exact counts updated).
5. **Re-verify**: per-change smoke + affected suites + one nightly
   cycle with zero recurrence before the bug is called closed.
6. **Report honestly**: local/merged/blocked/unverified labels,
   exact hashes and pass/fail/skip counts; a fix that is local only
   is said to be local only.

## Release gate (release candidate, local)

All of the following, in order, on the exact candidate tree; any
failure stops the release — never merge/release around a failure:

1. Full `make test` green (exact gate counts recorded; skips
   labelled with reasons).
2. Self-host byte identity: `make upgrade` stage2/stage3 objects
   byte-identical.
3. Formal checks green, negative controls failing as designed.
4. Sanitizer subset clean; TSan corpus race-free.
5. Differential subset: seed/self-host agreement on retained corpus.
6. Library re-verification, behaviour not compile-only: Nui,
   sklearn, NumPy/Matplotlib, Microdot (Pillow/Telegram library when
   in scope); name coverage is not depth parity and is labelled so.
7. Backend/web/database targeted suites + security checks
   (smuggling, SQL parameters, XSS escape) + load/soak plateau.
8. Platform/ABI matrix with execution evidence or explicit labels.
9. Benchmark report vs recorded baselines; regressions > 5% geomean
   or > 10% key row explained or fixed; checksums identical.
10. Version bump only when directed; clean source-only zip with
    SHA-256 recorded; binary and source deliverables separate.

## Release labels

- **Local only** until the user directs external publish; "publish"
  does not mean public without a named destination.
- No stable/1.0 claim until: external users, native Windows/macOS
  execution proof, security contact filled in, compatibility
  policy, and a long fuzz history under this process.
- Known exclusions stay named in every release note: C seed
  hardened, not verified; LLVM/libc/OS/TLS/databases outside the
  formal model; `unsafe`/FFI outside the safety model; crypto
  unaudited (post-quantum work audit-gated); guard budgets finite.
