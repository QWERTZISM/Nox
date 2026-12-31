# Blood-vs-Nox feature/library matrix (queue item 7, 28 Dec 2026)

Ledger analysis only: Blood pinned `c1d84da8` extraction
(`~/workspace/analysis/blood-feature-extraction/`), Blood **not
executed/built/imported** (owner declined for the release). Nox side
verified from this tree at 0.122.0. Name coverage ≠ depth: every
row in `evidence/blood-matrix-item7.csv` / `.json` carries an evidence
pointer and depth label. `complete` = comparable scope+tests in tree,
not production/audited.

## Denominator: 396 rows

| Part | Rows | Source |
|---|---:|---|
| A language/checker | 95 | 70 ledger + 11 verification + 14 Nox-ahead |
| B toolchain/testing | 121 | 68 ledger + 18 CLI verbs + 20 claims/testing + 14 Nox-ahead (+1) |
| C stdlib | 66 | 65 Blood std modules + packaging |
| D packages/apps | 114 | 90 pkg rows (119 labelled incl. subpackages) + 24 apps |

- nix_status: **partial 235, missing 70, nix-ahead 50, complete 41** (item 21 update 28 Dec; shader missing->partial, gpu partial narrower: SPIR-V subset + spirv-val + lavapipe software execution differential/pixel-diff, correctness only, no speed/vendor/CUDA claim; GPU.md + evidence/gpu-item21-20261228.md; was 234/71/50/41 after item 16, item 16 update 28 Dec; wasm32/WASI target landed, Claim2 partial->complete, freestanding/WASI/size-claim missing->partial, other 2 item-16 rows partial narrower; evidence/wasm-item16-core.md + wasm-item16-differential.md + wasm-stdlib-matrix.md; was 232/74/50/40 after item 15, item 15 update 28 Dec; cpu missing->complete, f16 missing->partial, other 5 item-15 rows partial with narrower remainders; evidence/simd-item15-20261228.md; was 231/76/50/39 after item 14, was 227/80/50/39 after item 13 tranche D, 212/106/50/28 at item 7). Item 14: 7 rows all partial (structured concurrency combinators + linear-ish Task/CancelToken/par_map in std/task_scope.nx 26/26; simple derive as nx derive tool generating ordinary Nox + std/soa.nx, 42 checks; quote/meta/reflection/const-eval VM/general trait-impl rejected labelled; evidence/structured-derive-item14-20261228.md). Item 13 CLOSED AS PARTIAL denominator 110 = 2 complete, 101 partial, 7 missing (kv, git, arrow, bitmap, snappy, objc, sketch) after tranche D (ui-host/pty/nx-term, grpc/proto/otel depth + nx-proto, nx-fd/nx-diff/nx-sql/nx-dev dogfood, utf16/worklist/graph/trie/msgpack/field_patch; evidence/library-item13d-20261228.md). Not claimed fully complete. Item 18 (kernel driver QEMU, 28 Dec): no matrix rows map to item 18 (0/396), counts unchanged; Nox-written Linux module projects/nix-driver (driver.nx zero unsafe + C shim) built vs Ubuntu 6.8.0-163-generic headers, QEMU guest 40/40 checks x2 load/unload cycles, unsigned-taint labelled, no real-hardware claim; evidence/kernel-driver-item18-20261228.md.
- verdict: **adapt 213, adopt 51, none-needed 75, reject 57**
- priority: P1 110, P2 108, P3 120, none 58
- size: S 104, M 141, L 76, XL 17, none 58
- queue: 13 library 110, 8 incremental 50, 10 checker 42, 12 testing
  20, 9 codegen 16, 11 inferred effects 8, 14 concurrency/derive 7,
  15 SIMD 7, 16 WASM 6, 21 GPU 2, 17/19/20 1 each, none 125

Reading: Nox breadth is ahead in std (225 vs 65 modules; HTTP/TLS/SQL/
web/Nui/regex exist in Nox std, absent in Blood std) and toolchain
(formatter, LSP, registry, coverage, Rocq proofs), but per-item depth
is mostly partial: capability exists under Python/Go-shaped names with
a named remainder. Only 28 complete + 50 nix-ahead rows need nothing.

## Top adopt/adapt priorities by queue item

- **8 Incremental (P1 18 in CSV; summary said 17):** DONE at
  closure granularity 28 Dec item 8 — read-tracked `nx check`/
  `nx test` verdict cache (HMAC-sealed, failures never cached,
  hit before staging), `nx test --changed` reaching selection,
  `tools/test_select.py` suite verdict cache + conservative
  selection, HMAC-sealed compile cache, `nx guide|map|show`,
  `--self-profile`. PARTIAL labelled: sealed precompiled std
  archive for cold builds (existing --separate unit cache +
  whole-closure caches kill repeat std work on hits; transparent
  cold archive not claimed), def-level cutoff/stored Def,
  diagnostic code registry, parallel jobserver, map
  hotspots/smells, bench verb, agent eval receipt. Measured
  (contention-labelled, load ~2, interleaved medians): sha256
  std-heavy compile cold 1212ms -> warm 101ms; collections
  456->101ms; hello 181->100ms (6120 B unchanged); nx check
  profile-cli 312->120ms; nx test demo 256->117ms. Evidence:
  `evidence/incremental-item8-20261228.md`, `tests/incremental.py`
  32 checks.
- **9 Codegen (P1 4):** DONE/PARTIAL 28 Dec item 9 — bounds
  elision widened (lo>0, negative offsets, distant init,
  nested loop; range(0-1) hole fixed), scalar at/set inline,
  borrowed v.at(i).field, HashMap stride fallback + load 1/2,
  bench gate tools/bench_gate.py (nx verb/hw counters/prove
  partial). Subset geomean after/before 0.9934, hash_int
  0.948, sieve 0.989; search/sha256 remain item 15, sieve
  bulk-fill + cross/opt/PGO/cdylib/PDB rows partial/reject
  as labelled in CSV. Evidence:
  evidence/codegen-item9-20261228.md.
- **10 Checker (P1 21):** DONE/PARTIAL 28 Dec item 10 — exact
  match/switch usefulness with missing witness, binder/wildcard/
  guard/range/or patterns, coherence holes closed (impl arity,
  non-marker bounds, enum/callback negative impls, one type
  namespace, generic implements at declaration), if-guard bounds
  narrowing with runtime fallback, loop-local slice shortening
  (frontend+seed). PARTIAL labelled: payload enums + variant/
  tuple/struct patterns, nominal refinement/requires-ensures,
  orphan rule, origin ceiling/partial-move/must-consume hook,
  for-each, alias, marker family, inference depth, F2. Rows:
  42 = 1 complete, 39 partial, 1 missing, 1 nix-ahead.
  Evidence: `evidence/checker-item10-20261228.md`,
  `tests/item10_checker.py` 51/51.
- **11 Inferred effects (P1 4):** DONE item 11 (partial rows
  labelled): `nx effects` invisible inferred summaries + error
  sets, L012 hidden-effect warning configurable, MemFs/FakeClock/
  FakeNetwork fakes; mandatory needs/fails/provide syntax
  rejected, layers/caps-grants remain partial.
- **12 Testing (P1 13):** DONE/PARTIAL 28 Dec item 12 —
  `std/testing_property.nx` tape property testing with
  ShortLex shrink + identity locking + replay tokens
  (1,500 passing cases; failing x shrinks to 11, token
  `nixprop1:42:1:11`), `std/testing_model.nx`
  explicit-state checker with honest
  PROVED/VIOLATED/BOUNDED/SAMPLED/UNKNOWN/
  GOAL_UNREACHABLE verdicts + deterministic sim over
  item-11 fakes, `tools/diff_fuzz.py` 500 programs ×
  8 configs (self/seed/hybrid, LLVM 19/17, O0/O2) =
  4,000 builds/runs, 0 mismatches, 97 panic-101;
  scale gates NOT met (differential 500/100k=0.5%,
  fuzz 500/1M=0.05% if credited, interpreter 0/50k),
  `tools/mutation_gate.py` on std/bit.nx: 120 mutants,
  108 killed, 8 equivalent survivors, 4 stillborn;
  oracle found+fixed bitfield_get_signed width-63/64
  cast bug. Rows: 20 = 8 complete, 8 partial,
  3 nix-ahead, 1 missing (VM reject). Evidence:
  `evidence/testing-item12-20261228.md`.
- **13 Library (P1 42, denominator 110):** TRANCHE A DONE/PARTIAL
  28 Dec — Set/algebra, generic heap, SlotMap, BitSet, BTree,
  Option/Result combinators, lazy iter, atomic-write, tz database,
  CLI subparsers/completions implemented depth-first (9 new std
  modules, 237 catalogued; slot_map/btree missing→complete, other
  touched rows stay partial with exact remainders in CSV).
  Evidence `evidence/library-item13a-20261228.md`,
  `tests/item13a_*.py`. Remaining std order: slice surface, sort
  contract, bytes/text, path/url depth, sync Barrier/Latch, JSON
  derive codec, typed arena, plus packages: watch/inotify,
  walk+gitignore, yaml, cron schedule, grammar/constrained
  decoding, regex Unicode conformance, http depth, terminal stack
  ansi→terminal→vt→tui (largest missing cluster), mcp server,
  dogfood apps bgrep/bfd/bjq. TRANCHE B DONE/PARTIAL 28 Dec —
  slice (owned-copy, borrowed labelled impossible), sort contract,
  bytes/text, path/url, Barrier/Latch/Semaphore, JSON derive
  codec, typed arena, watch/inotify, walk+gitignore, yaml, cron,
  grammar PEG (13 new std modules, 251 catalogued;
  watch/yaml/grammar missing→partial, 14 rows touched, exact
  remainders in CSV/headers). Evidence
  `evidence/library-item13b-20261228.md`, `tests/item13b_*.py`.
  Remaining: regex Unicode conformance, http depth, terminal
  stack ansi→terminal→vt→tui (largest missing cluster), mcp
  server, dogfood apps, rest of denominator. Whole item 13 not
  claimed: rows 110 = 2 complete, 85 partial, 23 missing.
- **14 Concurrency/derive (P1 5):** simple derive only, structured
  scope/fork/race/timeout library-level, linear task handle.
- **15 SIMD (P1 2):** DONE/PARTIAL 28 Dec item 15 — cpu probes complete, deeper asm, safe hardware SIMD, AVX2/SSE2 gated memchr, SHA-NI dispatch, f16/int128 libraries, binfmt reader, BLAS depth; 7 rows = 1 complete, 6 partial. Generic SSE2 default preserved.
- **16 WASM (6 rows, no P1):** DONE as WASI-hosted target 28 Dec — --target wasm32, 6-import preview1 runtime, Node+Wasmtime verified, browser demo Node-shim-verified (not browser-verified, no browser on host), panic proc_exit 101 labelled, stdlib matrix 108/177/17/2/2 of 306; remainders filesystem/sockets/threads/host float seam, pure freestanding, Rust size comparison not run.
- **17 Transpiler (1 row):** DONE/PARTIAL 28 Dec — tools/c2nix.py
  defined-subset C-to-Nox, UNSAFE-UNTIL-CLEANED banner + per-file
  unsafe/pointer/UB/divergence report, located exit-2 errors outside
  subset, differential PASS 45 FAIL 0 vs clang (37 corpus + 8
  unsupported), seed stretch 0/4 files (out-of-subset includes);
  remainders local headers, FILE*/scanf/callbacks, real free.

## Explicit rejects (57 rows)

Mandatory `needs`/`fails` syntax, unaudited pure crypto/TLS adoption
(keep OpenSSL; bls/kzg/secp256k1/merkle/quic rejected), arena-only,
Blood ownership holes, trait objects/half-features, macros/syntax
extensions, `mut T` type syntax, 195 env knobs, break-everything
pre-1.0, breadth without depth (audio/flac/pdf/parquet/lua/mermaid/
clone apps), REPL, hot-reload as language feature, AVX2 floor,
direct asm backend/BIR VM, target breadth without tested depth.

## Nox-ahead (50 rows, verified from tree)

Formatter idempotent corpus-gated (Blood: absent), LSP
completion/rename/references/semantic, DWARF variables, package
registry+solver+proxy, coverage, Rocq R1–R6+F1 274/274 closed +
109 SMT (Blood prover unproved, no SMT by design), checked
arithmetic traps + must-use Result, top-level/no-main, dict
literals, stored capturing closures, classes/virtual, Send/Sync
auto-derivation, small binaries (median 14,384 B), SQL/MySQL/pg/csv/
tar/decimal/cbor drivers, Nui GUI, bounds elision with proved
precondition.

## Spot verification (this item, exact)

- Example `check` sample: **15/20 pass**; 5 fails are import-path /
  seed-syntax examples (callback, database_sql, flow, interop,
  tooling), labelled, not hidden.
- Build+run sample: **4/5 pass** (demo Fibonacci, closures, math,
  bits); encoding.nx fails module-path resolution as invoked.
- Checked overflow: builds, panics `arithmetic overflow`, exit 101.
- `tests/checked_arithmetic.py`: PASS, 256 compiled runs.
- Formatter: `nx fmt` idempotent on demo.nx.
- Missing claims grep-verified 0 files: BTree, SlotMap, FieldPatch,
  Worklist in std/.

Guardrails on every adopt/adapt: keep simplicity/syntax (`function`,
top-level, no `main`), strength in compiler/checker/toolchain/
libraries, protect binary median ~14,384 B, compile speed, checked
arithmetic, generic SSE2 default. A row leaves the denominator only
when its named gap is closed and tested.
