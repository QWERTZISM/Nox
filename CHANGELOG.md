# Changelog — Nox

Reconstructed at 0.60 from the README release notes (the detailed
per-version evidence remains in
`docs/developer/history-*.md`; the README is now a concise front
page). Newest first. The 0.39 document roadmap (P0/P1/P2)
completes at 0.60; 0.60 is not a stable/1.0 release (see
MAINTENANCE.md). Everything under "Unreleased (0.122.0-dev)" is
local only: nothing published, pushed, signed, or version-bumped,
and 0.122.0-dev is not Stable.

## 0.122.3 — development prerelease

Linux ARM compiler kits, fixed array debug info, editor safety and performance gates. See [release notes](RELEASE-NOTES-0.122.3.md).

## 0.122.2 — development prerelease

Parallel module builds, verified cache reuse and checked power-of-two multiplication. See [release notes](RELEASE-NOTES-0.122.2.md).

## 0.122.1 — development prerelease

Faster byte search, edge comparisons and vector fills, plus compiler and linker optimizations. See [release notes](RELEASE-NOTES-0.122.1.md).

## 0.122.0 — licence and documentation update (30 Dec 2026)

Licence changed to **MIT** (copyright Qwert / zeroexlive) by owner
decision; GPL-2.0-only + runtime exception removed, SPDX headers
updated tree-wide, third-party licences unchanged (NOTICE).
Added AGENTS.md + docs/ai/ onboarding for AI agents, docs/technical/
architecture documentation, AI-agent contribution rules in
CONTRIBUTING.md, and the consolidated docs/verification/REPORT.md.

## 0.122.0 — first public release, renamed to Nox (29 Dec 2026)

First public release on GitHub (github.com/QWERTZISM/Nox).
The language is renamed from its development name NIX to **Nox**;
this is a branding rename only — the `nx` CLI, `.nx` source files,
`std/nx/` paths and environment variable names are unchanged, and
no code changes are needed (see MIGRATION-NOX.md). Includes the
item 28 full audit plus item 29 pre-publish closure:
single clean gate both LLVMs (30 Dec 2026, serialised quiet
host, no rerun substitution) — LLVM 19.1.1 169/169 suites,
93,907 checks pass / 0 fail / 16 skip; LLVM 17.0.6 169/169,
93,940 / 0 / 14; hello 6,120 B, selfhost byte-identical both.
Rocq 983/983 declarations closed, traceability 69 clauses
0 open, fuzz 1,000,000 inputs 0 crash/hang, differential
100,000 programs 0 mismatches, security audit 7 confirmed
findings fixed plus 4 needs-validation resolved, OSV scan
clean for shipped libraries. Not Stable / not 1.0;
explicitly unsigned with SHA-256 sidecars. Proof and audit reports:
docs/verification/README.md.

## Unreleased (0.122.0-dev) — item 28 full audit A–H (29 Dec 2026)

Local only, no publish/push/deploy, no version bump, not
Stable. Denominator 1,854 audit rows. Gate grew to 163 unique
suites: tranche B ran 158/158 on both LLVM 19.1.1
(92,757/0/9 checks) and 17.0.6 (92,789/0/9), rerun-substituted
after fixing a real Windows crt TLS bug and a Wine harness
TMPDIR abort (item 3's "Wine environmental" label was wrong);
C–G added 5 suites run in-tranche; no single clean 163 run
claimed. TSan select hang root-caused to missing fiber
switching and fixed (deliberate-race control still reports).
Library: 306/306 modules check-smoke + behavioural drivers,
652 checks. Extern dedup S7.1c in both frontends; WASM hello
executed in headless Chrome. Rocq 953/953 closed (558+261+
130+4), traceability 68 clauses 7/37/12/9/3, assurance ALL
PASS; channel type-confusion ×6 fixed, checkpoint ×2
contained/labelled (not class-c = 0). Security audit (pinned
skill ff8913ca, 477 files/48 units): 7 confirmed findings
fixed, 4 needs-validation, 4 rejected; unsafe recount 1,567
(900/42/625); secrets 0. Criteria re-scored 40 verified /
26 partial / 2 prior / 1 failed (N60) / 2 insufficient
(N17 moved). Evidence: evidence/item28-final-audit.md.

## Unreleased (0.122.0-dev) — standardization: publish-ready package (28 Dec 2026)

Local only, no publish/push/deploy, no version bump, not Stable.
README restructured from a 4,026-line historical log into a
concise professional front page (status table, compile-checked
quickstart, platform summaries, honest evidence labels; history
preserved here and in
`docs/developer/history-*.md`; placeholder badge URLs removed —
no public repository exists yet). Added `.gitignore`,
CODE_OF_CONDUCT.md (enforcement contact owner-to-fill), and
PUBLISH-CHECKLIST.md (one-owner-decision-away: destination +
security channel still owner-to-fill; version 0.122.0 unsigned +
SHA-256 sidecars already decided). CONTRIBUTING.md/SECURITY.md
placeholder/status lines refreshed. Secret/absolute-path scan of
publishable text recorded in evidence/standardize-publish.md.
Criteria unchanged: 39 verified / 27 partial / 2 prior / 1 failed
(N60) / 2 insufficient of 71.

## Unreleased (0.122.0-dev) — item 26 defcache renaming + unsafe delta fixes (28 Dec 2026)

Local only, no version bump, not Stable; full gate labelled NOT
rerun. Defcache global renaming fixed (initializer-only,
quote-aware reference collection; content-colour names; cycle
handling): cross-program sealed reuse 19/50 -> 45/51 units
(define units 18/33 -> 32/33). Unsafe delta audit fixes closed
all 56 delta class-c sites and the class-b site; final
classification a1368/b110/c8/d57 of 1,543, remaining class c =
8 known design sites, N24 stays partial. Rocq assurance ALL
PASS 773/773, selfhost byte-identical, hello 6,120 B. Evidence:
evidence/item26-summary.md.

## Unreleased (0.122.0-dev) — item 25 formal expansion A–F (28 Dec 2026)

Local only, no version bump, not Stable. Six Rocq tranches:
F2 refinement, checker model, cache model, codegen models,
targets/runtime model, stdlib/tools models — bringing the
checked total to 773/773 declarations closed under the global
context (436 theorems + 231 lemmas + 102 examples), 0
admitted/axioms. Verified models + subset refinement, not a
fully verified compiler; LLVM/C seed/bridge/runtime remain
trusted. Evidence: evidence/formal-item25A-20261228.md through
evidence/formal-item25F-20261228.md.

## Unreleased (0.122.0-dev) — item 24 macOS readiness (28 Dec 2026)

Local only, no version bump, not Stable. Cross-compiled Mach-O
drivers for x86_64 and arm64 (unsigned, unexecuted; native Mac
execution, signing, and notarization still owed). Bundled
libSystem abilist and Darwin `dlfcn` values fixed; libLLVM.dylib
discovery (beside-driver and Homebrew paths) added; native-Mac
source-build instructions documented in BUILDING.md, not yet run
on a Mac. Evidence: evidence/macos-readiness-item24-20261228.md.

## Unreleased (0.122.0-dev) — item 23 Windows compiler kit (28 Dec 2026)

Local only, no version bump, not Stable. Compiler cross-built
with mingw-w64 (`make windows-driver`): `dist-windows/
nxc-self.exe` + `nixc.exe` (PE32+ x86-64), Windows runtime
objects, `nx` launcher with `nx.cmd` shim, `install.ps1`.
Verified under Wine 9.0: `--version`, `check`, and `ir` run;
`build`/`obj` additionally need `libLLVM.dll` beside the driver
(none bundled). Native Windows execution still owed; MSVC not
claimed. Evidence: evidence/windows-compiler-item23-20261228.md.

## Unreleased (0.122.0-dev) — item 22 warm compile (28 Dec 2026)

Local only, no version bump, not Stable. Def-level incremental
codegen (`tools/tooling/defcache.py`): driver IR split into
per-define + globals units, unreachable defines never compile,
HMAC-sealed shared std archive with corruption/forgery
rejection and rebuild. Syntax, checked arithmetic, and the
generic SSE2 default unchanged. Evidence:
evidence/warm-compile-item22-20261228.md.

## Unreleased (0.122.0-dev) — item 21 GPU software correctness (28 Dec 2026)

Local only, no version bump, not Stable. Restricted-subset
SPIR-V 1.3 / Vulkan 1.1 generator (`tools/gpu_spirv.py`),
validated with spirv-val and executed on Mesa lavapipe
(software CPU renderer): compute and graphics kernels exact
within stated tolerances. Correctness/API only — no speed,
occupancy, vendor, or CUDA claim. Evidence:
evidence/gpu-item21-20261228.md.

## Unreleased (0.122.0-dev) — item 20 safety/RT profile (28 Dec 2026)

Local only, no version bump, not Stable. Safety profile checker
and WCET estimator with traceability record; demo control loop
deterministic and byte-identical on rerun. Certification and
chip-timing proof explicitly excluded. Evidence:
evidence/safety-item20-20261228.md.

## Unreleased (0.122.0-dev) — item 19 tiny embedded targets (28 Dec 2026)

Local only, no version bump, not Stable. Freestanding
`avr`/`msp430`/`cortex-m` targets with located rejections and a
defined embedded subset; firmware runs exact under simavr
(ATmega328P) and QEMU (Cortex-M), MSP430 link-blocked on runtime
helpers with no run claim. Emulator-only evidence; no
physical-board claim. Evidence:
evidence/embedded-item19-20261228.md.

## Unreleased (0.122.0-dev) — item 18 kernel driver proof (28 Dec 2026)

Local only, no version bump, not Stable. Pure-NIX Linux kernel
module body (zero unsafe/extern in the NIX part, C glue shim
labelled) loaded/unloaded under QEMU with guest checks 40/40
across two cycles; unsigned module taints the guest kernel,
labelled. No real-hardware claim. Evidence:
evidence/kernel-driver-item18-20261228.md.

## Unreleased (0.122.0-dev) — item 17 C-to-NIX transpiler (28 Dec 2026)

Local only, no version bump, not Stable. `tools/c2nix.py`
transpiles a defined C subset to readable NIX, rejecting
out-of-subset constructs with located `unsupported` errors;
output is banner-labelled unsafe until human-cleaned. No NIX
syntax change; no cc-class C compiler claimed. Evidence:
evidence/transpiler-item17-20261228.md.

## Unreleased (0.122.0-dev) — item 16 WASM/browser target (28 Dec 2026)

Local only, no version bump, not Stable. `--target wasm32`
builds a WASI preview1 module (exports `memory` + `_start`)
running under Node WASI, Wasmtime, or a browser shim; demo in
`projects/wasm-demo/`, limits in WASM.md. Evidence:
evidence/wasm-item16-core.md, evidence/wasm-item16-browser.md,
evidence/wasm-item16-differential.md.

## Unreleased (0.122.0-dev) — item 15 SIMD + asm (28 Dec 2026)

Local only, no version bump, not Stable. Deeper inline asm
(FP/SIMD/memory, 8 typed inputs, x86-gated forms), cpu
probes, safe hardware SIMD, runtime-gated AVX2/SSE2 String
memchr, SHA-NI SHA-256 dispatch (scalar fallback, not
audited crypto), Vector bulk fill, strict UTF-8 APIs,
f16/int128 libraries, binfmt ELF/PE reader, BLAS depth.
Benchmark interleaved/pinned/checksum, load1 0.74-0.81:
search 31.09->28.00ms (C 10.43), sha256 507.14->281.02
(C OpenSSL 114.21), sieve 156.50->153.87 (C 146.54),
case 90.48->83.82 (C 48.08), base64 parity 142.31->142.22
(widening reverted), utf8 strict 67.63->61.58 (C 42.76).
Hello 6,120 B, matrix 232/74/50/40. Evidence:
evidence/simd-item15-20261228.md.

## Unreleased (0.122.0-dev) — item 9 codegen (28 Dec 2026)

Local only, no version bump, not Stable. Bounds elision
widened under proof obligations (range lo>0, negative
offsets, distant pure init, nested-loop invariant; SMT
B11/B12), range(0-1) soundness hole fixed (now panics 101),
scalar Vector at/set inlined with guard retained, borrowed
v.at(i).field loads, HashMap load 1/2 + stride-cluster
fallback (adversarial 60x/19x), bench regression gate
tools/bench_gate.py. Subset geomean after/before 0.9934,
hello 6,120 B unchanged, selfhost byte-identical, assurance
ALL PASS. Evidence: evidence/codegen-item9-20261228.md.

## Unreleased (0.122.0-dev) — item 8 incremental compiler (28 Dec 2026)

Local only, no version bump, not Stable. Read-tracked
`nx check`/`nx test` verdict cache (HMAC-sealed entries,
failures never cached, hit before staging), `nx test
--changed` reaching-test selection, `tools/test_select.py`
suite verdict cache + conservative selection (`make
test-cached`/`test-affected`; `make test` remains the gate,
now 102 invocations with tests/incremental.py), HMAC-sealed
compile cache with TOCTOU recheck, `nx guide|map|show`,
`--self-profile`. Measured contention-labelled: sha256
std-heavy compile cold 1212ms -> warm 101ms, profile-cli
check 312->120ms, hello 6,120 B unchanged. Sealed
precompiled std archive for cold builds partial/labelled,
not claimed. Evidence:
evidence/incremental-item8-20261228.md.

## Unreleased (0.122.0-dev) — items 3-5: gate, benchmark, unsafe audit (28 Dec 2026)

Local only, no version bump, not Stable. Item 3 full gate:
LLVM 19.1 96/100 suites, 21,923 pass / 12 fail / 7 skip;
LLVM 17 97/100 suites, 21,925 / 10 / 7 (Wine environment
failures labelled; no clean gate claimed). Item 4 benchmark
vs clang C, 42 programs: geomean NIX/C 0.9908 (0.9886/41
vs prior 0.985), binary median 14,384 B, hello 6,120 B,
compile median 0.189 s session-labelled (ratio 1.11x C);
Blood half BLOCKED pending owner approval to execute the
Blood tree, not executed. Item 5 per-API unsafe audit:
1,288 sites classified, ten bug groups fixed including
three safe-code segfaults, 10 class-c sites remain, N24
partial (evidence/unsafe-audit-item5-20261228.md).
Criteria unchanged: 39 verified / 27 partial / 2 prior /
1 failed (N60) / 2 insufficient of 71.

## Unreleased (0.122.0-dev) — Rocq R1-R6 + F1 addendum (28 Dec 2026)

Local only, no version bump, not Stable. This addendum supersedes
the "Rocq proofs still UNCHECKED" line in the Phase 4-6 entry
below (kept as dated history): Coq 8.18.0 provisioned locally
(formal/rocq/PROVISIONING.md); R1-R6 and F1 frontend-to-model-IR
refinement checked, 98 theorems + 109 lemmas + 67 examples =
274 declarations, 274/274 assumptions closed, 0
Admitted/Axiom/Parameter/Hypothesis. F1 headline
check_real_sound (theories/RealIR.v): per-program on actual
frontend output 500/500 accepted with equal outcomes, textual
mutants rejected 1000/1000, straight-line int fragment only.
N14 stays partial (opt-in prototype, not shipped-pipeline
default); LLVM, C seed/bridge, runtime, Python IR translator
and frontend outside the F1 fragment remain trusted (see
formal/rocq/TRUSTED_BASE.md). No verified-compiler claim.

## Unreleased (0.122.0-dev) — mission Phases 4-6: tooling, validation, RC snapshot

Local only, no version bump, not Stable. Phase 4: versioned JSON
diagnostics/findings/test-results/search-index schemas, IR producer
stamp, formatter malformed-input safety, LSP Persian/incomplete-edit
session, gdb O0/O2 breakpoints, offline locking, API contracts
counted 845/3679, agent-task suite. Phase 5: paired benchmarks vs
baseline and C/Rust/Go references (contention-labelled, no
reproducible >5% regression), compile-time/RSS/latency/abstraction
measurements, LLVM 17 memmove-declaration bug fixed. Phase 6:
clean-install/upgrade/rollback/reproducibility evidence, SPDX SBOM
(SBOM.spdx.json), provenance record (PROVENANCE.json, unsigned -
owner signing blocked), SUPPORT.md lifecycle/platform/CI matrix,
RELEASE-RC.md RC decision with P0-open list. Security contact
still owner-to-fill (N60); Rocq proofs still UNCHECKED
(provisioning owner-pending). No syntax/API removal.

## Unreleased (0.122.0-dev) — mission Phase 3: library profiles

Local only, no version bump. PROFILE_CATALOG.md classifies all
225 std modules by brief order 1-6 and support level;
PROFILE_CONTRACTS.md documents ownership/errors/complexity/
allocation/thread-safety/platform for profile modules.
Runnable profile apps: projects/profile-cli (streaming UTF-8
validate/transform, atomic rename write), profile-service
(bounded workers/connections, 503 backpressure, deadlines,
SIGTERM drain), profile-data (JSON/CSV schema, capped zlib,
SQLite rollback), profile-nui (X11 window, Persian RTL,
DPI 2.0). tests/phase3_profiles.py (23 checks, in make test):
S3.6 precedence table made explicit in SEMANTICS.md matching
the parser (no parser change), view/arena matrix, Unicode
Persian/ZWNJ/bidi, scalar-vs-SIMD tail/NaN, seeded collections
model. No public API/syntax change.

## Unreleased (0.122.0-dev) — compile speed: lazy/parallel libLLVM, hash-cons index, fast incremental cache

Local only, no version bump, no push, full `make test` not run.
Drivers no longer DT_NEEDED libLLVM: it is dlopened on first
backend use (80-symbol X-macro table, $NIX_LLVM_LIB override,
embedded soname + fallbacks, incomplete library rejected whole)
and preloaded on a background thread for build/obj/lib/asm so
the load overlaps the frontend; check/ast/tir/ir/cfg and
frontend errors never load it (check hello ~18.5ms -> ~1.9ms).
Frontend: 128-bucket hash-cons index over module bindings with
proven-suffix fast path in find_binding_scan, structure-serial
lookup cache, no-namespace unit-lookup skip, deferred-mod
table_hash; emitted IR byte-identical (examples 78/78, compiler
obj stage identity), compiler check ~2.60s -> ~1.69s. nx compile
cache: stat-fingerprint toolchain identity (scandir, no hashing
356 libc files per hit), cached backend identity, in-process
import-header parser (scanner-verified on 356 files, bails to
driver on doubt), lazy argparse/tempfile/shutil/dataclasses,
parallel closure hashing; hit hello ~209ms -> ~87ms contended
(Python startup now dominates; direct driver build ~49.5ms
beats cc 55.9ms / clang 97.5ms hello -O2 in same session).
Lazy import body compilation and ld.lld direct link explicitly
rejected (semantics / byte-identity). Windows/macOS loader
paths guarded, native-untested. Report:
~/workspace/analysis/NIX-compile-speed-0122.md.

## Unreleased (0.122.0-dev) — formal/fuzz campaign Phases 0-13 + bug fixes

Local only, no version bump, no push, full `make test` not run.
Feature registry (formal/FEATURE_REGISTRY.md), compiler crash fuzz
(5000 seed + 600 self, 0 crash/hang), seed/self differential
(2000 programs, 1860/1860 excluding documented S9 seed limits,
120/120 executed), reference interpreter (1200/1200), 40 new SMT
theorems (109 total, formal_check wired), translation validation
expansion + constant-divisor elision fix, C seed ASan/UBSan
campaign, runtime soak, parser fuzz (2596 hostile, 0 crash/hang),
backend/library/platform/perf re-verify, continuous-fuzzing doc.
Bugs found and fixed: fixed-array[65536] compiler SIGSEGV (memset
zeroing >=4096), Vector OOB panic reason, preemption -38 at -O2
(.nixgen section ranges), StringMap O(n^2) remove (backward-shift,
17.0s->0.08s), TOML/XML invalid UTF-8 acceptance + XML decl
grammar, HTTP chunked oversize 413, BorrowedView at(view,i)
overload, must-use Result regressions in tests/examples.
Honest label unchanged: verified models + subset translation
validation, not a verified compiler; plan scale gates (1M fuzz
inputs, 100k differential, 50k interpreter) not yet met.

## Unreleased (0.122.0-dev) — IR buffer grows dynamically, no 16 MiB cap

Local only, no version bump, no push, full `make test` not run.
`bridge_append` rejected accumulated IR past 16 MiB ("IR buffer
exhausted") even though the buffer already realloc-doubled, so
the OurBit bot (~1.3 MB source, 21,831,003 B IR) could not build
on 0.122 and had to stay on the 0.119 tree. The cap is removed:
growth is doubling realloc with size_t overflow checks, failure
means genuine OOM (diagnostic now "out of memory accumulating
IR"); the ir-object recovery reader grows the same way. New
tests/ir_buffer.py (3,000 functions, >16 MiB IR, build+run+
ir-object) wired into `make test`. Verified: ir_buffer 4/4,
selfhost stage2=stage3 byte-identical, structure 19, semantics
172, modules 62, literals 36/0; OurBit bot builds on 0.122 via
its build.sh (default tree updated) and selftest 32/32.

## Unreleased (0.122.0-dev) — remaining honest gaps: vector/sieve versioning, SWAR text, float/compile

Local only, no version bump, no push, full `make test` not run.
Generic x86-64/SSE2 only (no AVX2/FMA by owner decision); checked
safety and must-use Result preserved, `main()` deferred. Width-
versioned Vector push chunks, strided-set unroll, SWAR case,
resize doubling fill, html/base64 fast paths, integer shortest
float format + fast parse (byte-identical, fuzz clean), minimal
direct link. Report: ~/workspace/analysis/NIX-remaining-gaps-0122.md.

## Unreleased (0.122.0-dev) — P6 Xu-queue tranche: brotli/zstd/Argon2 seams, FFT/BLAS/SIMD, checker JSONL, GIF/BMP/JPEG

Local only, no version bump, no push, full `make test` not run;
four P6 suites wired into Makefile. Clean-room only. Brotli/zstd
one-shot + Argon2id via weak host seam (native Linux; bundled/
Windows/macOS fail closed err 38, labelled; unaudited crypto).
FFT radix-2, BLAS-shaped arena ops, scalar-fallback SIMD lane
types (checked/wrapping labelled, no hardware claim), i32-vector
helpers, strconv format/parse completion. Checker JSONL protocol
(never executes target), doc semantic map, generic-cap audit,
size/PGO profiles labelled unsupported in driver (not faked),
diag golden corpus. GIF/BMP codecs, JPEG baseline decode subset,
WebP header parse only (pixel decode err 3, labelled),
FixedArray/bitfield helpers/TaggedValue; language audit probes
pin field-disjoint/fixed-array/bitfield/union current behaviour.
Serial verification: p6_seam 39/39, p6_numeric 2059/2059,
p6_tooling 45/45, p6_image_lang 98/98, p5_stdlib 205/205,
p5_tooling 51+1 labelled skip, ownership 987 (nxir rebuilt),
semantics 172, async 46/46, concurrency 22/22, stdlib_nx 505.
Report: ~/workspace/analysis/NIX-p6-queue-0122.md.

## Unreleased (0.122.0-dev) — P5 Xu-queue tranche: compiler lowering, linear regexp/search/bigmath, stdlib breadth, tooling audit, runtime/P4 leftovers

Local only, no version bump, no push, full `make test` not run;
five P5 suites wired into Makefile. Clean-room only (Xu is
commercial-licensed; no Xu code/text/tables copied); must-use
Result stays, `main()` deferred per owner decision. Compiler:
cold branch weights on guards, range-proven arithmetic elision,
branchless pure `&&`/`||`, proven effects metadata, inlinehint
for tiny bodies; overflow/OOB still panic 101. Strings: Two-Way
prepared search, Aho-Corasick, Thompson-NFA/PikeVM linear regexp
(backrefs/lookaround = compile error), BigInt/BigRat, decimal
completion subset, SafeHtml contexts. Stdlib: TOML, CBOR, pure
LZ4 + compression facade (brotli/zstd labelled err 38 at P5),
JWT HS256/scrypt/HPKE base (Argon2 labelled err 38 at P5), DNS
wire codec, OAuth2 PKCE, xxHash/suffix array, SVG charts.
Tooling: tools/tooling/audit.py fail-closed/TODO/CT/migration/
capability/package/stats/fuzz/semantics-map/lint gates.
Runtime: bidi L3/L4 mirroring, tr/fa/ar collation tailoring
subset, streaming deflate (fixed-Huffman, labelled), send-side
select + ctx set forms, ScopedTasks, runtime Obligation,
saturating deadlines. Serial verification: p5_compiler 30/30,
p5_strings 1209/1209, p5_stdlib 205/205, p5_tooling 51 + 1
labelled skip, p5_runtime 10/10, structure 19, semantics 172,
literals 36/36, modules 62, must_use_result 47/0, bounds_elim
41/0; make upgrade stage2=stage3 byte-identical, promoted to
nxc-self. Report: ~/workspace/analysis/NIX-p5-queue-0122.md.

## Unreleased (0.122.0-dev) — P4 queue: small-sort networks, stack copying/select set, 4-block AES/streaming inflate, DT_NEEDED/bidi/mmap-write

Local only, no version bump, no push, full `make test` not
run; the four P4 suites are wired into the Makefile test
target. A (sort/StringMap): scalar/bool segments of 2..12
sort by branchless Batcher odd-even mergesort networks,
13..23 by network-12 + insertion tail (monotonic-sample
guard; string/record keep insertion); `Vector<bool>` sort
was inverted (signed i1 compare) and is false < true now;
records may define ordered comparison operators returning
bool, so `Vector<Record>` sorts through `operator >`;
`StringMap<V>` accepts move-only V (put/take transfer,
copy-out forms rejected at the call site for move-only V).
Not stable, as before. B (runtime): parked-stack copying
(x86_64 asm switch only; above 8192 live tasks, shallow
parked stacks <= 2048 bytes copied to heap, pages returned
MADV_DONTNEED, restored to the same address on dispatch;
channel-send parks, deep stacks, small live counts and
ucontext targets never copy; opt out
`async_set_stack_copy(false)`/`NX_ASYNC_STACK_COPY=0`) and
reusable borrowed `AsyncSelectSet<T>` (no Vector clone per
wait, fairness rotation, closed+open parks instead of
busy-spinning). C (crypto/inflate): AES bulk path is now
four blocks paired in 64-bit planes (ECB/CBC-decrypt/CTR/
GCM; CBC-encrypt serial single-block), still no
secret-indexed tables/branches at source level, GHASH
precomputed shifted-H basis — GHASH-bound and unaudited,
no FIPS/constant-time machine claim; `ZlibInflateStream`
streaming inflate over the labelled libz seam (<=64 KiB
chunks, output cap, `unused_input()`, 64-stream table) and
PNG row decode streaming IDAT through it (no
whole-inflated/pixel buffer non-interlaced; Adam7 labelled
buffered fallback). D (platform): DT_NEEDED split (only
referenced seam libraries link; hello/mmap/common libc
only), UAX #9 bidi in `std/unicode_bidi.nx` (P1-L2,
Unicode 15.1 tables, offline BidiTest 770241/770241 +
BidiCharacterTest 91707/91707; no L3/L4 mirroring,
single-line per paragraph), mmap write support
(`mmap_open_write`/`mmap_create_write`, set_byte/write_at/
fill/sync/resize; read-only writes err EROFS; POSIX tested,
Windows twin compile/link only, execution untested), and
`pyi_parse_i64` INT64_MAX+1 now err 2 instead of panicking.
Integration: `std/nx/aes.nx` split into `aes_core.nx` +
modes and `posix_async_core.inc` split with
`posix_async_core2.inc` under the 1,200-line structure cap
(behavior-identical); `--race` links keep the full seam
library set (GC off there, so the DT_NEEDED mask would
under-link). Tests (serial): structure 19,
p4_sort_stringmap 17/17, p4_runtime 15/15,
p4_crypto_inflate 450/450, p4_platform 44/44, semantics
172, modules 62, must_use_result 47/0, bounds_elim 41/0,
async 46/46, concurrency 22/22, stdlib_nx 505,
p3_unicode 478; `make upgrade` and `make selfhost-check`
stage2=stage3 byte-identical. Remaining queue: locale
tailoring, bidi mirroring L3/L4, streaming deflate,
select_ctx set, RAM/task floor, AES GHASH-bound/unaudited,
Windows mmap/inflate execution untested, then version
bump + full gates when directed.

## Unreleased (0.122.0-dev) — P3 queue: sort run detection, JSON throughput, Unicode titlecase, check-mode IR skip

Local only, no zip/version claim. Sort: segments of 256+
first take one adjacent-pair run scan — already-ascending
(equal included) segments finish in O(size), descending
segments are reversed in place, and the scan bails to the
existing pdqsort-class partition as soon as both
directions are violated (NaN floats bail too). 1M i64
sort-only CPU, best of 30, contention-labelled: sorted
~10.6 -> ~1.13ms, reverse ~10.5 -> ~1.49ms, equal
~1.69 -> ~1.13ms, random/organ/sawtooth at parity,
mostly-sorted ~13.8 -> ~13.5ms. Not stable, as before.
JSON: large-object key index (>32 keys), inline i64 parse,
single-pass string parse, index accessors; 10k-key object
parse ~65x, int array 1.50x, Go marshal 1.38x (contention-
labelled), outputs byte-identical, UTF-8/surrogate strictness
preserved. Unicode: unicode_title/title_text/is_cased match
Python str.title() exhaustively over all scalar values
(Python boundary rule labelled; bidi still a gap).
Compiler: check mode skips IR-string construction in hot
lowering helpers; 300-function check RSS 89.5 -> 78.5MiB,
600-function 133.5 -> 110.9MiB, diagnostics/exit codes and
IR output byte-identical. Tests: p3_sort 6/6, p3_json
274/274, p3_unicode 478, p3_compiler 87/0, structure 19,
semantics 172, modules 62, must_use_result 47/0, selfhost
stage2=stage3 byte-identical. Full make test not run.

## Unreleased (0.122.0-dev) — P2 queue: branchless partition, buffered/select handoff, GHASH/PNG rows, arena/Result-overwrite

Local only, no zip/version claim. Sort: branchless block
partition (pdqsort-class) for scalar segments >=256 with
monotonic-sample guard; random 1M sort-only CPU ~133 -> ~70ms
(~1.9x, contention-labelled), still ~2x Rust pdqsort; fixed a
pre-existing prev-pivot leak across segments/sort calls that
could segfault a second large string sort. Runtime: direct
handoff extended to buffered channels, select, and join;
select wakeups were silently discarded without a timeout
(deadlock) — fixed; buffered pingpong 546 -> 234ms, spawn+join
115 -> 80ms; RAM/task parked ~4,630 -> ~4,390B (4KiB stack
page floor; Go ~2,699B still ahead). GHASH: precomputed
shifted-H basis, branchless mask-select, no secret-indexed
tables; GCM ~1.18x interleaved under contention, AES now
dominates; still unaudited. PNG row API png_open_rows[_capped]
/ PngRowReader: O(width) state beyond the whole-inflated
buffer (zlib seam is whole-buffer, labelled), Adam7 buffered
fallback labelled is_buffered(). Compiler: panic-site keying
+ segmented append builders cut compile RSS slope
0.78 -> 0.37MiB/function (300f 261.7 -> 150.1MiB, 1200f
966.4 -> 485.8MiB, IR byte-identical). Result
overwrite-before-check is a must-use error; checked overwrite
(retry pattern) is now legal (SEMANTICS S6.24). Tests:
p2_sort 7/7, p2_runtime 14/14, p2_crypto_png 790/790,
p2_compiler 26/0 plus serial re-verification in the
integration report. Full make test not run.

## Unreleased (0.122.0-dev) — P1 queue: collections, rendezvous/RSS, AES/PNG, quadratic tables/bounds

Local only, no zip/version claim. HashMap: mask + triangular
probing, tombstone O(1) remove/take (was whole-table rebuild;
delete-heavy 1204ms -> 2.0ms), reserve(); iteration order
documented. Sort: ninther pivot, Bentley-McIlroy fat partition
on repeated pivot, pattern-defeating shuffle; adversarial
patterns much faster (organ 135 -> 71ms), random 1M at parity
(~140ms), branchless block partition remains the gap to Rust
pdqsort. Rendezvous channels: direct task-to-task handoff, one
context switch per hop (pingpong/rendezvous ~2.6x faster,
~270ns/hop contention-labelled); idle RSS workers=2
17.23 -> 12.68MiB, workers=0 5.49 -> 4.37MiB via clean-page
trim (idle only, refaults under load); RAM/task unchanged.
AES: bitsliced composite-field S-box, paired-block bulk,
word-level GHASH, no secret-indexed tables; AES-256-GCM
0.28 -> ~11MB/s (~42x), still unaudited/no production claim.
PNG decoder std/nx/png.nx: all color types/bit depths,
PLTE/tRNS, Paeth, Adam7, CRC per chunk, fail-closed caps,
zlib seam for inflate. Compiler: panic intern table segmented
(300-function compile 672.8 -> 243.0MiB, 1200 functions now
completes instead of OOM, IR byte-identical); bounds proofs
widened to computed offsets and guarded while loops, and a
soundness bug fixed (range(0,len(v)+1) was wrongly proven;
now panics 101). Bounds layer extracted to
bootstrap/frontend_bounds.nx at integration (1200-line cap).
Tests: p1_collections 5, p1_runtime 8/8, p1_crypto_png
117/117, p1_compiler 3/0, bounds_elim 41/0 plus serial
re-verification in the integration report. Full make test
not run.

## Unreleased (0.122.0-dev) — edge windows, bounds elimination, must-use bindings

Frontend tranche (local only, no zip/version claim).
Edge snapshots: if/loop/switch/break/goto ownership edges
are capture windows over the segmented binding table
(segment references + start offsets); no whole-table
string is materialized per edge, equality/merge scan only
the local prefix, goto labels slice only the local prefix.
Join diagnostics unchanged. Bounds-check elimination:
range(0,len(v))/range(0,v.length())/range(0,storage_count())/
range(0,N) loops prove exactly-indexed accesses in range
after a whole-body shrink/mutation prescan; Vector.at/set
inline, native/string/fixed-array/storage guards omitted,
every unproven access still panics exit 101 (SEMANTICS
S6.3). Must-use Result extended to unused named bindings
and parameters; _-prefixed names are the explicit discard
(S6.24); in-tree std discard sites renamed to _-prefixed
form (semantics unchanged). Tests: bounds_elim 24,
must_use_result 47, semantics 172, literals 36, modules
59, structure 19, ownership 987. Full `make test` not run.

## Unreleased (0.122.0-dev) — remaining-queue tranche

Binding table segmented (no whole-table copy per register/
consume; large-file compile RSS -25% at 300 functions, IR
byte-identical, self-host byte-identical); checked element
access emits `getelementptr inbounds` (guard unchanged;
true bounds hoisting not done — LLVM already hoists).
Must-use Result: bare/literal discard of `Result<T,E>` is a
compile error with a Result-specific diagnostic; explicit
discard is `let _ = ...;` (SEMANTICS S6.24, frontend-only,
seed has no Result). `StringMap<V>` owned keys (churn RSS
7.1 vs 26.3 MiB legacy). Unicode NFC/NFD/NFKC/NFKD
exhaustive-verified vs Python; grapheme GB9c Indic
conjuncts (InCB data 15.1, rest of Unicode data 15.0;
full GraphemeBreakTest.txt conformance); DUCET root
collation in new `std/unicode_collate.nx` (UTS #10,
allkeys 15.1, shifted variable weighting, contractions/
expansions/implicit weights, no locale tailoring);
JSON parsing strict UTF-8 (invalid UTF-8, lone/invalid
surrogates, unescaped controls rejected in
`std/nx/json.nx` and, through it, `std/encoding_json.nx`). Read-only mmap
`MappedFile`. Compile-cache LRU eviction (512 MiB/256
entries default). Tests: must_use_result 35, compile_cache
43, views_arena 28, unicode_stream 1533, unicode_collate_json 286. Full `make test`
not yet run; no zip claimed.

## Unreleased (0.122.0-dev) — nx compile cache

`nx compile build|obj|lib|asm source.nx -o out [driver options]`:
content-hash cache for direct driver builds, keyed by entry +
transitive imports + mode/options + compiler identity (driver and
launcher bytes, LLVM backend line, runtime objects, bundled libc,
cross-linker env). Uncacheable invocations fall through to the
driver uncached; corrupted entries are rebuilt, never delivered.
std:web/web object: 22.6s/818MiB uncached, ~0.7s/50MiB hit
(contention-labelled). tests/compile_cache.py 28 checks
(eviction and binding-table split landed in the later
remaining-queue tranche above).

## 0.122.0-dev — Borrowed views and TempArena (tranche B)

Std-only, no frontend/runtime change. `BorrowedView` index
ranges over Vector/String (`view/view_slice/view_length`,
copy-out overloads `at(view,i)`/`get(view,i)`/`clone(view)`
so the move-only reject is unchanged, `String.view_*`
compare/hash/scan) read a subrange without clone/substring
copies or consuming the owner; the owner re-validates the
range at every access, so stale/forged views trap. New
`std/arena.nx` TempArena: checkpoint/rewind (LIFO) over one
owned buffer with capacity reuse and epoch-invalidated
views, the safe replacement for legacy-string churn; the
legacy monotonic arena itself is unchanged (untracked raw
views cannot be rewound safely). SEMANTICS S6.23.
Tests: tests/views_arena.py 20/20. Bench
(tests/bench_views_arena.py, shared box, min of 5): struct
subrange sum clone-whole 318 ms vs view 17.6 ms (plain at()
18.6 ms); string view_hash at parity with substring+hash
(hash loop dominates); 1M discarded concats 70.2 MiB peak
RSS / 66 ms vs TempArena churn 10.4 MiB / 23 ms.

## 0.122.0-dev — Unicode tables and streaming IO (tranche C)

New `std/unicode.nx` + generated Unicode 15.0.0 tables
(`std/unicode_tables.nx`, `tools/gen_unicode_tables.py`):
strict UTF-8 validate/decode/encode with first-invalid byte
offset, full locale-independent lower/upper/casefold
(exhaustively hash-verified over all 1,112,064 scalar
values against Python, incl. Final_Sigma), UAX #29 grapheme
segmentation GB1–GB13 (GB9c Indic conjunct, Unicode 15.1,
not implemented — labelled). No normalization/collation/
titlecase/word segmentation/bidi yet. New `std/stream.nx`:
buffered FileReader/FileWriter with bounded-memory chunked
reads, seek/tell, fsync, RAII close, over 8 new `nx2_fd_*`
host-seam entry points (POSIX tested; Windows twin written,
native-untested). Streaming 256 MiB read: 955 ms at
11.3 MiB RSS vs whole-file cap rejection at 64 MiB.
Tests: tests/unicode_stream.py 447 checks.

## 0.121.0-dev — Explicit wrapping arithmetic; field-bench hex fix

Found by field benchmark Phase 1 (C/Rust/NIX compute):
hex literals containing e/f digits (0x1e, 0x1f, 0xFF) were
misread as exponent/float-suffix in primary_number and
rejected as f32. Radix detection now runs first.
Regression in tests/literals.py (35 checks).

Explicit wrapping arithmetic: ordinary `+ - *`, unary `-`,
`/`, `%` stay checked and panic on overflow (unchanged).
New reserved intrinsics `wrapping_add/sub/mul/neg/div/rem/
shl/shr` wrap modulo 2^width at the operand type in both
the frontend and the C seed (SEMANTICS S3.7); division by
zero still panics, signed minimum / -1 wraps, shift counts
are masked. Gates: semantics 172 checks (12 new S3.7
cases, both compilers), literals 36/36, modules 59,
panic 64/64, selfhost stage2/stage3 byte-identical.
Full gates (split run after VM restarts, all 59 suites):
12,727 PASS, 6 skipped (gdb, live postgres x2, live mysql
x2, real-gRPC), 0 failures. Fixes en route: website/
tutorial version badges, lint-cap helper extractions in
frontend_vector/frontend_expr, wine/objdump test-harness
robustness. Field-bench Phase 3 (strings/text) fixes:
quadratic legacy-string indexing in html/urllib/base64/
common (text_byte + reserve), Boyer-Moore-Horspool
String.find, SHA-256 K table, float parse fast path,
float format result-buffer parse, clone-based case maps,
owned-input quote/decode/escape APIs. Field-bench Phase 4
(numerics): Xoshiro256 RNG + monte_carlo_pi_count in
std/numeric (bounded-counter wrapping_add pattern, monte
410ms->parity), std/nx/math slim imports (compile
1.98s->0.62s, binary 182->51KiB), statistics explicit
common import. No release zip claimed for 0.121 yet.

## 0.120.0-dev — Performance optimization tranche

Profile-driven hot-path work, no language/API/safety
change: JSON key-scan arena-copy elimination (hoisted
escaped.to_string()), zero-copy PyBuilder.finish, direct
integer append (no heap digit buffer), base64/hex exact
reserve + direct hex digits, channel ring division
elimination, rendezvous fast-path skip, cached quantum
clock, single-writer counter store-increments, HTTP
fd-index rebuild + epoll MOD elimination per request,
linear String.join/Vector.extend drains. Gates: 12,732
PASS, 4 skipped (tooling fmt, real-gRPC interop, live
MySQL x2; LLVM 19.1.1), 0 warnings; selfhost
byte-identical. Bench (shared box, contention labelled):
JSON object parse/get/dump 75.4 -> 9.6 ms median;
spawn w1 1388 -> 1009 ms, rendezvous 315 -> 257 ms,
ping-pong w2/w4 ~243 -> ~204 ms, buffered flat; web
4534 -> 7763 req/s 1 worker (Go same-run ratio
1.12 -> 1.25). Go still wins spawn/ping-pong; text arena
still monotonic. Handbook chapter 54.

## 0.119.0-dev — Concurrency performance tranche

Sharded queues/pooling/channel fast path, no language or
async API change: per-worker ring deques + global deque
spinlocks, atomic-published registries, per-worker task
arenas/stack caches (batched refill/flush), per-channel
buffered fast path, pooled payload slots with seam detach,
lock-free yield/completion/local picks, CAS wake handshake
+ in-flight deadlock tokens, TSan annotations for spinlock
synchronization. Seam split adds posix_async_spawn.inc.
Regression: MPMC buffered + spawn/yield churn +
close-drain/destroy-stale in tests/concurrency.py (22
checks). Gates: 12,725 PASS, 4 skipped (gdb session, real-gRPC interop, live MySQL x2; LLVM 19.1.1), 0 warnings; selfhost byte-identical; examples parity vs 0.118: 55 IR-identical (modulo version) + 23 same-error, 0 diffs. Bench vs Go 1.22.2 and vs 0.118
in the release report (shared box, contention labelled):
buffered channels and multi-worker spawn/rendezvous
improve materially; Go still wins spawn/ping-pong — not a
blanket concurrency killer.

## 0.118.0-dev — Unification of 0.115 with 0.116–0.117

Three-way merge (base 0.114) of the 0.115 concurrency line
into the 0.116 single-process + 0.117 group-borrowing line.
Code overlap was version strings only; docs sections unioned;
handbook concurrency chapter renumbered 50 -> 52. Stray
`bootstrap/stage2.o.tmp.*` and `Makefile.orig` artefacts from
the parent zips dropped. Gates: 12,714 PASS, 4 skipped (gdb session, real-gRPC interop, live MySQL x2; LLVM 19.1.1), 0 warnings; selfhost byte-identical; parity vs both 0.115 and 0.117: 55 IR-identical + 23 same-error, 0 diffs; upgrade+recovery from both 0.115 and 0.117 verified.

## 0.117.0-dev — Valen-inspired group borrowing tranche

Diagnostics first: `--diag-json` renders every diagnostic
(error and notes) as one JSON object per line
(file/line/col/severity/message); text format stays default
and verdicts are unchanged. `noalias`: call-site only, on
fresh caller-allocated sret/indirect ABI buffers (proven by
construction, frontend + C seed); declaration/definition
sides and every other pointer parameter stay unannotated —
borrow_mut/slices/string/receiver are not provably
non-aliasing parameters in the current IR. Churn group
borrowing: inside `borrow_mut`, further `borrow`/`borrow_mut`
of the owner joins the alias group (mutable aliases coexist,
writes visible through all); owner drop/move and live slice
at reborrow stay rejected, no shared->mut upgrade, shared
group alias const, aliases lexical/non-escaping. No syntax
change; frontend-only (seed divergence documented).
`formal/group_borrow.smt2`: 8 z3 theorems G1-G8, 69 total;
verified model, not compiler proof. `tests/valen_group.py`
39 checks. Kill criteria: examples parity vs 0.116 (no
accepted program may reject), Microdot differential rebuild,
checker-time sanity. Based on 0.116 (itself based on 0.114);
rebase onto 0.115 may be needed when concurrency lands. Gates 12,670 PASS, 4 skipped (tooling gdb session, real-gRPC interop, live MySQL x2; LLVM 19.1.1), 0 warnings; selfhost byte-identical; parity vs 0.116 78 examples 0 diffs; Microdot differential rebuild 35/35; upgrade+recovery from 0.116 verified.

## 0.116.0-dev — Single-process web mode (workers=0)

Optional Rust model for `std/web`: `config.workers=0` makes
`web_serve_supervised` serve in the current process — no
supervisor spawn, no worker recycle
(`max_requests_per_worker` ignored), `reuseport` forced
off, startup line announcing the mode, graceful shutdown
drain in-process; direct `WebServer.serve()` gets the same
contract. Tradeoff documented in WEB.md: a handler panic
exits the whole process (101) with no restart and no
recycle bounds arena growth, where `workers>=1` keeps
supervisor isolation/restart unchanged (`workers=1` with
recycle still supervised). Negative `workers` is rejected
with -22 (EINVAL) instead of clamped. The supervisor now
installs its signal handlers before spawning workers: a
SIGTERM while workers were already answering health
checks but the supervisor had not installed handlers yet
killed it by default action (rc -15, orphaned workers);
gate-exposed under contention, fixed and re-verified
(web/web_backend/web_single). Regression
`tests/web_single.py` (written first; failed on the 0.114
base where workers=0 + default recycle spawned a supervised
child). Measured idle RSS (shared box, contention labelled): bench app workers=0 8.0-8.1 MiB vs workers=2 22.1-22.3 MiB (supervisor + 2 workers); minimal hello web app 5.6 MiB vs 17.3 MiB. The <10 MiB idle-RSS target is met in single-process mode; the Rust bench reference remains lower at 4.4 MiB. Gates 12,631 PASS, 4 skipped (tooling gdb session, real-gRPC interop, live MySQL x2; LLVM 19.1.1), 0 warnings; selfhost
byte-identical; parity vs 0.114 78 examples, 55 IR-identical modulo version, 23 same-error, 0 diffs; upgrade+recovery
from 0.114 verified (see release report). Based on the
0.114 tree; a rebase onto 0.115 may be needed when the
concurrency tranche lands — no 0.115 contents are claimed.

## 0.115.0-dev — Concurrency tranche

M:N async scheduler with work stealing and SIGURG
preemption (see README/LANGUAGE.md/SEMANTICS.md S6.11).
Default 1 worker preserves 0.78 FIFO cooperative order;
`async_set_workers(n)`/`NX_ASYNC_WORKERS` opts into parallel
workers (per-worker deques, global queue, steal-half,
measured counters), spawn from any task/OS thread, task
migration under the Send/Sync proof. Preemption on by
default (10 ms quantum) switches out never-yielding hogs
only from compiler-generated code; seam/libc/FFI is never
preempted mid-operation, stripped binaries report it
unavailable, cancellation stays cooperative. Mutex/RwLock
owner identity is the task inside a fiber. Seam split into
posix_async_core/sched + posix_fs_async (each <1,200
lines). `tests/concurrency.py` in make test;
`tests/bench_concurrency.py` vs Go goroutines.
Gates: 12,630 checks, 4 skipped (LLVM 19.1.1), selfhost byte-identical, parity vs 0.114 55 IR-identical + 23 same-error, 0 diffs; upgrade/recovery from 0.114 verified. Bench vs Go 1.22.2 (medians of 3, shared 1.5-CPU box, load labelled in report): parallel CPU parity/win, ping-pong ~1.9x slower, channels 1.5-2.4x slower, spawn 1.6-7.3x slower (single scheduler mutex), RAM/task ~1.8x, binary 6.5x smaller — not a blanket concurrency killer yet..

## 0.114.0-dev — Jobs performance tranche

Durable job queue `std/web/jobs.nx` (`WebJobQueue`, in the
`std:web/web` facade) fixing jobs enqueue, the weakest
0.113 bench scenario (0.48x Go, 0.42x Rust). Root cause:
WAL checkpoint starvation under multi-connection writers
(default autocheckpoint attempts blocked from restarting
the WAL, page copies + fsync on the commit path, unbounded
WAL growth). Fixes: checkpoint ownership
(`wal_autocheckpoint=0` + `journal_size_limit` + periodic
`wal_checkpoint(RESTART)`), batch claim/complete (one write
transaction per batch), partial queued/running indexes,
lease reclaim (at-least-once), short-nap sqlite busy
handler (`set_busy_timeout`; `PRAGMA busy_timeout` replaces
it, documented). Durability not weakened: ack after commit,
synchronous=NORMAL default, FULL durable mode, no async
ack. `tests/web_jobs.py` regression (disjoint claimants,
lease, busy error, WAL bound, backlog shape). Gates 12,598 PASS, 4 skipped (tooling, real-gRPC interop, live MySQL x2; LLVM 19.1.1), 0 warnings; selfhost byte-identical; parity vs 0.113 78 examples, 55 IR-identical modulo version, 23 same-error, 0 diffs; upgrade+recovery from 0.113 verified (see release report).

## 0.113.0-dev — Flip-Rust backend tranche

Zero-copy backend hot paths, profiler-guided: frontend
bulk primitives (extend_from/append_from/take/adopt_from),
append_owned buffer adoption, bulk seam stage/output,
in-place HTTP parse with leftover + buffer-capacity
recycle, PyHeaders blob/spans (NUL values survive,
value_contains), direct response framing, offset-scan
router, borrowed multipart, scalar SHA-256 with virtual
padding (round-bound, no large speedup claimed), SQLite
prepared-statement cache with DDL invalidation, lazy
linking (function sections, --gc-sections/--as-needed,
internalize+globaldce hosted -O2 executables, lazy
profiler tables). Health allocs ~98 -> 34/request; <20
and idle-RSS <10 MiB targets not met. 0.112 binary growth
was a static sqlite/lzma link artifact, not crypto.
Gates 12,575 PASS, 4 skipped (gdb session, real-gRPC interop, live MySQL x2; LLVM 19.1.1), 0 warnings; selfhost byte-identical; parity vs 0.112 78 examples, 55 IR-identical modulo version, 23 same-error, 0 diffs; upgrade+recovery from 0.112 verified (see release report).

## 0.112.0-dev — Cryptography depth

Pure-NIX public-key stack in std/nx/: bignum (26-bit limbs,
Knuth D, Montgomery), crypto_hash (SHA-2/HMAC without the
host seam), crypto_rng (/dev/urandom), ct helpers, strict
DER/PEM, RSA (keygen/PKCS#1 v1.5/PSS/OAEP/CRT+blinding),
ECDSA P-256/P-384 (RFC 6979), X25519 (all-zero rejection),
Ed25519 (small-order rejection), X.509 parse/verify/chain/
hostname + local-CA issuance. AES S-box computed per byte
(no secret-indexed tables), GHASH mask-based; aes/chacha no
longer link the host seam transitively. tests/crypto_depth.py
KATs (RFC 6979/7748/8032, FIPS 197, GCM), negatives, and
OpenSSL cross-checks both directions. Not externally
audited, no FIPS claim; TLS handshake crypto remains the
OpenSSL seam (CRYPTO.md). Gates 12,526 PASS, 5 skipped (LLVM 19.1.1),
0 warnings; selfhost byte-identical; parity vs 0.111
78 examples, 55 IR-identical modulo version, 23 same-error, 0 diffs; upgrade+recovery from 0.111 verified (see
release report).

## 0.111.0-dev — Beat-Go backend tranche

std/web correctness + hot-path work, profiler-guided.
Supervisor shutdown/poll loops drain into a fresh vector
(the old swap_remove(0)+push rotation skipped workers at
workers>=3). Worker recycle: pid-staggered thresholds,
SIGUSR1 replacement handoff to the framework supervisor
(NIX_WEB_SUPERVISOR_PID; Windows stub ENOSYS, drain-only
fallback), 500ms accept grace, backlog drain before
listener close, Connection: close on draining responses —
zero keep-alive drops in the regression fixture and the
full bench. workers=1 with a recycle limit now runs
supervised so recycle hands off instead of exiting. SSE
finite batches frame with Content-Length + keep-alive.
Hot path: precomputed route segments, allocation-free
ASCII case-insensitive header lookup, JSON children as
copyable canonical text with O(1) access and direct
dumps fast path, observability-off dispatch without
span/config clones, one-allocation root context, cached
Date header, flat reactor event parsing, throttled reap.
New internal module std/web/http_parse.nx (split for the
1200-line cap) and seam nx2_signal_pid. Bench (same
contract, 64 keep-alive, shared box): SSE parity with
Go, template/rate-limit/WebSocket/DB-create ahead, JWT
verify/upload/jobs/health still behind Go — full table
in the release report. tests/web_backend.py regression
fixture (supervisor shutdown, recycle zero drops, SSE
framing/keep-alive, router precedence, JSON shapes).
Gates 12,509 PASS, 4 skipped (gdb session, real-gRPC interop, live MySQL x2; LLVM 19.1.1), 0 warnings; selfhost byte-identical; parity vs
0.110 78 examples, 55 IR-identical modulo version, 23 same-error, 0 diffs; upgrade+recovery from 0.110 verified (see
release report).

## 0.110.0-dev — Full profiler (Go pprof depth)

`std/profile.nx` + seam profile fragments: CPU sampling
with symbolised stacks, heap allocation-site profile with
in-use tracking, block/mutex contention profile, fiber
dump with park waits, folded stacks, flamegraph SVG/HTML,
gzip pprof protobuf (verified readable by `go tool pprof`),
extended `/debug/pprof/` endpoints, `NIX_PROFILE` env
autostart and `nx profile run|flame|top`. Opt-in and off
by default; PROFILE.md states limits (depth 16, line
numbers 0, inlined frames as containing function, stripped
binaries degrade to dladdr/hex, heap/block must be started
before measured work, profile endpoint defaults to text).
Handbook ch45, history-0-110, tests/profile.py. Gates 12,480 PASS, 4 skipped (gdb session, real-gRPC interop, live MySQL x2; LLVM 19.1.1), 0 warnings; selfhost byte-identical; parity vs 0.109 77 examples, 55 IR-identical modulo version, 22 same-error, 0 diffs; upgrade+recovery from 0.109 verified (see release report).

## 0.109.0-dev — BUILDING.md + README quickstart

Documentation tranche, no language/stdlib change. New
BUILDING.md with the exact verified build chain
(`make nxc-self std/host.o std/nx_host.o nx-tools`, hello
`app.nx`, collections demo, `make selfhost-check`, LLVM 19.1/17
requirement with 20.1 measured fallback) and troubleshooting
for the failures hit building the 0.102 zip: plain `make`
builds only the C seed `nixc` (first Makefile target), missing
`std/host.o` / "run make nx-tools", and `ld.lld` not found (the
LLVM linker, not a DLL; cross-link only). README gains a
Quickstart above the release history; website install snippet
corrected to the same chain (it named a `hello.nx` the zip does
not ship). tests/building_docs.py gates the documented chain
against the Makefile targets. Handbook ch44, history-0-109.
Gates 12,378 PASS, 4 skipped (gdb session, real-gRPC interop, live MySQL x2; LLVM 19.1.1), 0 warnings; selfhost byte-identical; parity vs 0.108 77 examples, 55 IR-identical modulo version, 22 same-error, 0 diffs; upgrade+recovery from 0.108 verified (see release report).

## 0.108.0-dev — Formal verification compiler tranche

Formal semantics/checker vs the 0.102 ownership model plus
per-program translation validation, honestly not a verified
compiler (FORMAL.md, formal/README.md, SEMANTICS S6.21):
formal/core_semantics.smt2 (checked-i32 core, 16 z3 theorems:
trap iff out of range/zero divisor/INT_MIN/-1, progress,
determinism, branch/environment/sequencing, while variant),
formal/branch_join.smt2 (strict join equality vs the
ownership model, 12 theorems: mixed joins and loop move/drop
rejected, cleanup/defer phase preserved across joins; 61
theorems total across four SMT files), and
tools/translation_validate.py (reference semantics vs IR
lowering shape vs executed output/trap for the core subset;
out-of-subset labelled, never passed).
tests/formal_compiler.py in make test: proof check + negative
controls, 124 generated translation-validation programs, 18
branch-join conformance cases, 124 two-binding ownership
sequences expanding the 0.102 644-program conformance. No
language/stdlib change. Handbook ch43, history-0-108.
Gates 12,324 PASS, 4 skipped (gdb session, real-gRPC interop, live MySQL x2; LLVM 19.1.1), 0 warnings; selfhost byte-identical; parity vs 0.107 77 examples, 55 IR-identical modulo version, 22 same-error, 0 diffs; upgrade+recovery from 0.107 verified (see release report).

## 0.107.0-dev — Guard budget relief

All resource guard budgets x4: combined source 4 MiB, 256
modules, 2,097,152 indexing / 16,777,216 scanned tokens,
8,192 bindings per body, 32,768 enums/interfaces, 65,536
callbacks; C seed limits likewise. Declaration-table hash
buckets widened x4 (tables_b.nx split) cutting dense-input
peak RSS roughly 4x on declaration-heavy sources. Dense/
adversarial proof in tests/guard_budgets.py. Gates 12,038 PASS, 4 skipped (gdb session, real-gRPC interop, live MySQL x2; LLVM 19.1.1), 0 warnings; selfhost byte-identical; parity vs 0.106 and upgrade+recovery from 0.106 verified (see release report).

## 0.106.0-dev — Nui GPU renderer

GLX/OpenGL textured-quad present in std/nui/gpu.nx (opt-in,
link -lGL): FBConfig context, ARGB texture upload, swap,
readback pixel-diff; software X11 presenter is the fallback
when no GL context exists. Executed under Xvfb on Mesa
llvmpipe (labelled, not a discrete GPU); readback
pixel-identical to the software framebuffer in gates.
Gates 12,020 PASS, 3 skipped (real-gRPC interop, live MySQL x2; LLVM 19.1.1); selfhost byte-identical; parity vs 0.105 and upgrade+recovery from 0.105 verified (see release report).

## 0.105.0-dev — Nui OS depth (clipboard/IME/drag-drop/a11y)

X11 executes OS clipboard (ICCCM CLIPBOARD, UTF8_STRING +
TARGETS), XDND v5 drag-and-drop (text/uri-list, source and
target), IME (XIM committed text, pure-NIX dead-key fallback
composition), and an accessibility tree published as a
window property with focus traversal. Pure logic in
std/nui/osdepth.nx; seam in platform_x11.nx. Windows/macOS
seams declare the same surface, native execution not
claimed. Labelled: a11y property dump, not AT-SPI/DBus.
Gates 12,007 PASS, 3 skipped (real-gRPC interop, live MySQL x2; LLVM 19.1.1); selfhost byte-identical; parity vs 0.104 and upgrade+recovery from 0.104 verified (see release report).

## 0.104.0-dev — Nui real glyphs (Arabic/Persian + emoji)

Pure-NIX Nui text now renders real glyphs beyond ASCII:
502 Arabic/Persian/Latin alpha glyphs and 82
palette colour emoji + 13 clusters generated from Noto Naskh Arabic /
Noto Color Emoji (OFL 1.1, tools/gen_nui_glyphs.py) into
std/nui/glyphs.nx; contextual shaping with lam-alef
ligatures, ZWNJ/ZWJ, combining marks and basic bidi visual
order in std/nui/textshape.nx, applied inside
draw_text/text_width so every component benefits; emoji
picker and rtl_text draw real glyphs. Labelled subsets:
13 common ZWJ/flag/skin-tone clusters render whole,
other sequences as base glyphs; bidi is one RTL level. Gates 11,991 PASS, 3 skipped (real-gRPC interop, live MySQL x2; LLVM 19.1.1); selfhost byte-identical; parity vs 0.103 and upgrade+recovery from 0.103 verified (see release report).

## 0.103.0-dev — restored website design

Official website restored to the owner's original HTML design
(dark glass/orb/bento layout) with current content: bench
1.093x C (0.100 run, six 1.038x, RSS 14.4 MiB, compile
0.098s), gates 11,970 PASS at 0.102, Go parity queue
0.91-0.99 complete, remaining C things 0.101, formal
ownership model 0.102 (verified model, not verified
compiler), honest limits gated by tests/docs_examples.py
(badge = driver version, limit needles). Zero external
refs; desktop/mobile screenshots verified; publish-local
website copy mirrored. No language/stdlib change. Gates 11,971 PASS, 4 skipped; parity vs 0.102 77 examples, 55 IR-identical modulo version, 22 same-error, 0 diffs; selfhost byte-identical; upgrade+recovery from 0.102 verified.


## 0.102.0-dev — formal ownership model

Formal verification ownership core (FORMAL.md, formal/,
SEMANTICS S6.20): SMT-LIB model of the binding state
machine (move/borrow/borrow_mut/drop/defer/destructor/
closure capture/fiber escape/Send-Sync guards) with
z3-checked theorems by invariant induction — no
use-after-move/drop, no aliasing mutable borrow, cleanup
exactly once (obligation transfers on move/capture/spawn),
borrow escape impossible, defers exactly once before
destructors, spawn requires Send / sharing requires Sync;
Send/Sync derivation equations with boundary theorems
(record iff fields, Mutex Sync iff Send, Rc/legacy string
neither, borrow capture never Send, no laundering by
nesting). Consistency (sat) checks keep theorems
non-vacuous; negative-control mutant must be caught.
tests/formal_ownership.py in make test: proof check via
tools/formal_check.py (user-local z3, skips labelled when
absent), exhaustive BFS mirror, generated-program
conformance vs the compiler with exactly-once destruction
observed. Labelled model, not full compiler proof. No
language/stdlib change. Handbook ch38, history-0-102.
Gates 11,970 PASS, 4 skipped; parity vs 0.101 77 examples, 55 IR-identical modulo version, 22 same-error, 0 diffs; selfhost
byte-identical; upgrade+recovery from 0.101 verified.

## 0.101.0-dev — remaining C things

C-gap audit + implementation (CINTEROP.md, SEMANTICS
S5.5/S5.6/S7.5): arbitrary inline asm with
constraints/clobbers (unsafe-only, control-flow templates
rejected), checked pointer byte arithmetic and
pointer/integer casts, backward-only cleanup-checked
goto/label, select_type, atomics depth (8/16-bit,
fetch-and/or/xor), std/cinterop.nx varargs both
directions + checkpoint (setjmp equivalent, invalid jump
-EINVAL) + POSIX signals, signed bitfield helpers,
nx cheader header translator. Deliberate exclusions
labelled (bitfield declarations, forward goto, variadic
externs, preprocessor). Handbook ch37, history-0-101,
tests/cinterop.py. Gates 11,291 PASS, 4 skipped;
parity vs 0.100 77 examples, 55 IR-identical modulo version, 21 same-error, 1 new-only (cinterop), 0 diffs; selfhost byte-identical;
upgrade+recovery from 0.100 verified.

## 0.100.0-dev — website/docs to the 0.99 Go-parity state

Documentation only; compiler and stdlib unchanged (version
strings only). Website badge 0.92 → 0.100, gate card to the
0.99 count (11,164 PASS, 4 skipped), new Go-parity section
0.91–0.99, ecosystem numbers labelled client-ceiling /
contended / RSS loss, limits stated (native Windows/macOS
smoke owed, zero external users, no third-party module
ecosystem, not stable/1.0). Publish-local website mirrored
byte-for-byte. Tutorial +2 lessons (list/dict literals,
checked arithmetic); handbook ch36; history-0-100.
`tests/docs_examples.py` extended: tutorial lessons compiled
and run with output checked, website badge checked against
driver version, honest-limit phrases required. Website
render screenshots owed (no screenshot tooling on build
box). Gates 11,216 PASS, 4 skipped, LLVM 19.1.1; parity vs 0.99 76 examples, 55 IR-identical modulo version, 21 same-error, 0 diffs; selfhost
byte-identical; upgrade+recovery from 0.99 verified.

## 0.99.0-dev — ecosystem proof (Go parity, final item)

`examples/ecosystem/`: one items API in Go (net/http,
middleware auth, database/sql/SQLite, Prometheus metrics,
health probes) and NIX (std/web, id-based middleware,
std/sql, observability opt-ins), with `tests/ecosystem.py`
running the identical 27-request contract byte-for-byte
(health/metrics semantic) and `examples/ecosystem/load.py`
for the serialized load comparison. ECOSYSTEM.md reports:
93% of Go throughput under a Python-client ceiling on a
contended box, 2.19 vs 7.15 MiB binary, faster startup,
higher RSS. Handbook ch35. Compiler unchanged. Gates
11,164 PASS, 4 skipped, LLVM 19.1.1; parity vs 0.98
0 diffs; selfhost byte-identical; upgrade+recovery
from 0.98 verified.

## 0.98.0-dev — tooling (Go parity)

`nx fmt` depth: gofmt flags (`-l`/`-d`/`-w`/`--check`, stdin,
directories, `./...`), import sorting, case dedent,
trailing-comment alignment, `} else {` joining,
ternary/operator spacing, block comments in the lexer;
idempotent + token-preserving over the shipped corpus (gated).
`nx vet`: 14 token-stream analyzers (printf, unreachable,
unused, shadow, divzero, shift, selfassign, boolcompare,
nilcompare, appenddiscard, deferloop, lockcopy, structtag,
loopvar) with `--checks`/`--json`. Module proxy protocol:
`tools/proxy.py` server (`nx proxy-serve`, verified mirror,
`@v/list`/`.info`/`.mod`/`.zip`/`@latest`/sumdb) and client
(`nx proxy`, `NXPROXY` fallback/`off`/`direct`, verified
cache, `nx install --proxy`). Build tags: `//nix:build`
expressions, legacy `// +build`, GOOS/GOARCH filename
suffixes, `--tags`, per-target source/test selection in the
launcher (lockfiles/digests untouched). Cross-compile:
`nx build --all-targets` builds all seven targets in one
command against bundled libc stubs (zero SDK) with hashed
`build/dist/manifest.json`; `--target X --exe` single-target
form. Compiler unchanged. Tests: tests/tooling_parity.py 90
checks loopback. Gates 11,096 PASS, 4 skipped, LLVM 19.1.1; parity vs 0.97:
75 examples, 62 IR-identical modulo version, 13 same-error
both, 0 diffs; examples/tooling.nx new-only; selfhost
byte-identical; upgrade+recovery from 0.97 verified. Not
stable/1.0.

## 0.97.0-dev — testing (Go parity)

Test runner (`std/testing_core.nx`): explicit closure
registration (no discovery), TestT shared-state handle,
error/fatal/skip/helper/cleanup/tempdir/setenv,
assertions, subtests via testing_subtest (no forward
type references for a t.run method), table tests,
parallel tests/subtests on OS threads, filter glob,
shuffle, timeout reporting. Benchmarks
(`std/testing_bench.nx`): Go calibration, ns/op, B/op,
allocs/op via new seam allocation counters
(nx2_alloc_count/bytes, weak allocator interposition
on Linux/glibc forwarding via dlsym RTLD_NEXT incl.
under --race, -1 labelled unavailable elsewhere incl.
Windows stubs), MB/s,
timer controls. Fuzzing (`std/fuzz.nx`): seed corpus,
xorshift64 mutation operators, dictionary, coverage
feedback into corpus, iteration/time budgets, ddmin
minimisation, hex corpus persistence; errors 4201-4203.
Coverage (`std/coverage.nx` + tools/coverage.py behind
`nx cover`): line/branch registry, Go coverprofile
text with #branch markers, profile merged against
lexical source scan, thresholds, JSON. httptest
(`std/httptest.nx`): recorder + result snapshots,
assertion helpers, loopback server ephemeral port;
errors 4301-4302. Facade `std/testing.nx`. Tests:
tests/testing.py 110 checks loopback. Gates 10,991 PASS, 4 skipped,
LLVM 19.1.1; parity vs 0.96: 74 examples, 55 IR-identical modulo version, 14 same-error both, 5 additive seam declarations + line/offset names; examples/testing.nx new-only; selfhost byte-identical;
upgrade+recovery from 0.96 verified. Not stable/1.0.

## 0.96.0-dev — observability (Go parity)

Structured logging (`std/slog.nx` + `std/slog_attr.nx`):
Go `log/slog` levels (DEBUG=-4..ERROR=8, custom offsets),
typed attrs incl. groups/duration/time, JSON and text
handlers (stderr/file/memory/discard), With/WithGroup
merging, LevelVar, replace rename/drop rules, multi-logger,
default logger, trace-correlated `log_ctx`. Metrics
(`std/metrics.nx`): Prometheus counter/gauge/histogram
registry with label sets, text exposition 0.0.4 (cumulative
buckets, escaping), process collector, default registry,
HTTP auto-instrumentation; registration errors 3901-3905.
Tracing (`std/trace.nx` + `std/trace_propagation.nx` +
`std/trace_otlp.nx`): OpenTelemetry provider/tracer/span,
parent-based/ratio samplers, limits, bounded queue, W3C
traceparent/tracestate/baggage propagation through carriers
and std/context, OTLP/HTTP JSON exporter (requeue, retry,
partial success, env config) against a labelled local fake
collector. Health (`std/health.nx`): liveness/readiness/
startup checks and verdict JSON, TCP probe. Web opt-ins:
`/metrics`, `/healthz`/`/readyz`/`/livez`/`/startupz`,
server spans, slog access log. Facade
`std/observability.nx` (`obs_init`). The deprecated
`std:py/` import alias is removed (rejected naming the
`std:nx/` replacement). Tests: tests/observability.py
146 checks loopback. Gates 10,845 PASS / 4 skipped,
LLVM 19.1.1; parity: 73 examples, 59 IR-identical modulo version, 14 same-error both, observability.nx new; selfhost byte-identical;
upgrade+recovery from 0.95 verified. Not stable/1.0.

## 0.95.0-dev — crypto/tls + ACME (Go parity)

Go `crypto/tls` depth (`std/tls.nx`, TLS.md): `TlsConfig`
version/cipher/ciphersuite/group/ALPN policy with Go
suite-name mapping and validation, mTLS
none/request/require + client-CA list, `TlsCertificate`
load/inspect/rotate, `TlsCertStore` SNI multi-cert
(exact/wildcard/strict, reload-if-changed on accept),
session export/resumption + `TlsSessionCache`,
tickets-disabled and ticket-key rotation, X.509
inspection, EC P-256 self-signed/CSR. ACME client
(`std/tls_acme.nx`): directory/nonce/badNonce-retry,
ES256 JWS account, order, http-01 + tls-alpn-01
(RFC 8737 acmeIdentifier), finalize, download — against
a labelled local fake ACME server, no public CA.
OpenSSL seam gains policy/SNI/session/x509/EC calls;
Apple/Windows ENOSYS labelled. Tests: tests/tls.py
117 checks loopback (Python ssl + NIX cross-checks,
fake ACME verifies JWS/nonces and validates challenges
for real). Gates 10,692 PASS / 3 skipped,
LLVM 19.1.1; parity 72 examples: 69 identical modulo version/offset names, 2 additive seam declarations + line offsets, database_sql also PySocket/PySslContext owned-field layout; examples/tls.nx new-only; selfhost byte-identical;
upgrade+recovery from 0.94 verified. std:py alias
extended, removed after 0.95. Not stable/1.0.

## 0.94.0-dev — encoding (Go parity)

Go `encoding/*` depth (`std:encoding`, ENCODING.md):
JSON streaming encoder/decoder (chunk-fed, Token stream,
More/InputOffset), Go marshal shapes (HTML escaping,
U+2028/29, invalid-UTF8 replacement, NaN/Inf err 3001),
Valid/Compact/Indent preserving literals, schema-ish
validation (type/required/properties/items/enum/bounds/
lengths/additionalProperties/format) with path errors;
gob wire-compatible subset (scalars/bytes/slices/maps/
named structs nested, type descriptions, zero omission;
Go cross-decodes both ways) + binary endian/varint;
CSV reader/writer depth, XML marshal/indent + token
decoder (strict/entities/auto-close), multipart
writer/reader depth; base64 Encoding objects
(raw/url/strict), hex offsets/dump, base32, ascii85,
quoted-printable. No reflection/struct tags, labelled.
Tests: tests/encoding.py golden vectors (Go 1.22 fresh
process per gob value, Python 3.12) + live Go cross-check
when obtainable (SKIP otherwise). Gates 10,555 PASS /
3 skipped, LLVM 19.1.1; parity 71 examples 0 diffs
modulo version/offset names; selfhost byte-identical;
upgrade+recovery from 0.93 verified. std:py alias
extended, removed after 0.94. Not stable/1.0.

## 0.93.0-dev — database/sql (Go parity)

Unified Go `database/sql` surface (`std:sql`,
DATABASE.md): `SqlDB` pool (max open/idle, lifetimes,
idle-time, wait timeout, stats), `SqlTx` (isolation,
savepoints), `SqlStmt` prepared (PG named/MySQL
COM_STMT/SQLite re-prepare), typed `SqlValue` args,
typed + nullable scanning, migrations
up/down/to/status/version with checksums, context
variants (err 1004/1005). Drivers PostgreSQL/MySQL/
SQLite behind one interface, unified `?` placeholders,
DSN parsing; PgRows gains column type OIDs and named
prepared statements. Tests: tests/database_sql.py
108 checks, live against all three servers when
obtainable (printed SKIP otherwise). Gates 10,482 PASS / 3 skipped,
LLVM 19.1.1; parity 70 examples 0 diffs modulo version/offset names; selfhost byte-identical;
upgrade+recovery from 0.92 verified. std:py alias
extended, removed after 0.93. Not stable/1.0.

## 0.92.0-dev — context/concurrency (Go parity)

`std/context.nx` context propagation (cancel/deadline/
values/cause/without_cancel, ambient per-fiber/per-thread
current) through fibers/channels (`std/context_async.nx`),
web handlers (request context, app request timeout,
middleware values) and DB/HTTP clients (ctx forms, err
1004/1005); `std/errgroup.nx` first-error-cancel structured
tasks on fibers and OS threads (`std/thread_job.nx` closure
thread jobs, new seam `nx2_thread_start_closure`);
`std/sync_go.nx` WaitGroup/Once/Pool/SyncMap; `--race`
LLVM TSan instrumentation + `tools/race_report.py` +
RACE.md assessment (corpus clean, deliberate race
reported, seam ThreadSlot.done race found and fixed).
Tests: tests/context_concurrency.py 10 checks. Gates
10,347 PASS / 3 skipped, LLVM 19.1.1; parity 69 examples (68 identical modulo
version/offset names, send_sync additive decls only); selfhost byte-identical; upgrade+recovery from
0.91 verified. std:py alias extended, removed after 0.92.
Not stable/1.0.

## 0.91.0-dev — net/http depth

HTTP/2 over TLS with ALPN + HTTP/1.1 fallback through one
WebApp (`std:web/http_depth`: HttpsServer/web_serve_tls,
https_connect, h2_connect_tls; ssl seam ALPN selection,
server preference, no-overlap falls back to HTTP/1.1),
server timeouts (read_header/read/write/idle, 408,
non-sliding deadlines), graceful-shutdown draining
(shutdown_timeout_ms, supervisor SIGTERM to all workers),
id-based middleware chain composition (onion,
short-circuit, ctx items/protocol/started_ms),
pprof-equivalent endpoints (opt-in; fiber+thread dump,
heap stats, cmdline, SIGPROF CPU profile start/stop and
seconds form). HTTP/3/QUIC assessed in HTTP3.md, not
claimed. TLS accept loop is synchronous; reactor TLS
termination and WebSocket/SSE over TLS not claimed.
Supervisor split to std/web/supervisor.nx (line cap);
std:py alias extended one release, removed after 0.91.
Tests: tests/http_depth.py 53 checks. Gates 10,305 PASS / 3 skipped,
LLVM 19.1.1; parity 55 examples 0 diffs; selfhost
byte-identical; upgrade+recovery from 0.90 verified.
Not stable/1.0.

## 0.90.0-dev — std/py renamed to std/nx

`std/py/` becomes `std/nx/` and the host seam
`std/py_host.c`/`std/py_host/` becomes
`std/nx_host.c`/`std/nx_host/` (object `std/nx_host.o`, internal
bridge flag renamed likewise). Imports are `std:nx/...`; the old
`std:py/...` spelling and relative paths canonicalizing under
`std/py/` are a deprecated alias for one release — resolved to
`std/nx/`, one stderr warning per importing file/spelling, IR
identical to the new spelling (`tests/rename_nx.py`, 14 checks).
The `nx` launcher validates/warns the same way. Test suites
renamed `tests/stdlib_nx*.py`; reference pages regenerated as
`api-std-nx-*.md`; docs/handbook/website/locks updated.
Historical entries below keep the old paths. Alias removed after
0.90. Gates 10,231 PASS / 3 skipped, LLVM 19.1.1 (+15 vs
0.89); parity 55 examples 0 diffs; selfhost byte-identical;
upgrade+recovery from 0.89 verified. Not stable/1.0.

## 0.89.0-dev — Python list/dict literals and indexing

`[a, b]` is `Vector<T>` and `{k: v}` is `HashMap<K,V>`
(`bootstrap/frontend_literal.nx`, a new frontend layer),
types inferred from the first element or the expected type;
empty literals require an annotation, mixed types are a
compile error naming both types, dict keys stay
integer/`string`, duplicate keys replace. Nested literals,
trailing commas, temporary method/index use with exactly-once
cleanup, and `xs[i]`/`m[k]` read/write indexing on bound,
field-held, captured and temporary collections (negative
vector indices wrap; out-of-range/missing-key panics).
Desugars to constructor + `push`/`put` in source order: the
canonical let-bound literal is IR-identical to the old form
modulo source-offset string names (parity checks in
`tests/literals.py`, 34 checks). Old forms unchanged.
Frontend-only, seed rejects literals (SEMANTICS S6.13/S9).
Gates 10,216 PASS / 3 skipped, LLVM 19.1.1. Not stable/1.0.

## 0.88.0-dev — Bundled libc headers/stubs (Zig-inspired)

Cross-build with zero SDK/sysroot setup: 63 original bundled
headers (`libc/include/`), text abilists (glibc oldest-version
stubs so binaries run on older glibc, musl dynamic stubs,
mingw `.def` import libraries generated by the bridge, macOS
libSystem `.tbd` stubs from documented ABI, no proprietary SDK
content; `libc/LICENSES.md`), original crt/startup sources,
and `bootstrap/libc_link.c` generating stub libraries on
demand into a cache while cross-compiling the runtime seams.
New `--libc glibc|musl|mingw|libsystem|system`; bundled by
default cross-target, legacy paths preserved. Hello/backend/
Nui fixtures cross-build every target (`tests/libc.py`, 35
checks); qemu/Wine execution, macOS and musl link-labelled
only, native Windows/macOS not claimed. clang+ld.lld still
required. Gates 10,162 PASS / 3 skipped, LLVM 19.1.1 (+43 vs 0.87: libc 35, platforms +1, docs/release/structure +7 over new files). Not stable/1.0.

## 0.87.0-dev — Website/docs/handbook (no behavior change)

Documentation only, plus version strings. Reference regenerated
by the new in-tree `tools/gen_reference.py` (140 modules, 1,708
declarations, 1,581 public methods, 3,508 search entries); the
committed reference had stale counts and missing index rows.
Beginner handbook chapter 24 (performance/`--cpu`); developer
history pages 0.78/0.85/0.86/0.87. README/AGENT-HANDOFF brought
current from 0.84; MIGRATION.md covers 0.85-0.87. `website/`
ships in-tree with zero external references and honest 0.86
numbers; render screenshots owed (no browser tooling). Gates
10,119 PASS / 3 skipped, LLVM 19.1.1. Not stable/1.0.

## 0.86.0-dev — Optimization/performance (measured only)

Kept, each measured interleaved against 0.85 with correctness
gates: hashmap probe no longer divides (power-of-two mask,
wrap-by-select; map kernel ~3% faster, non-power-of-two and
cap=1 covered); text arena chunk 64 KiB -> 1 MiB (checking
compiler.nx 1.78 s/841 MiB -> ~1.0 s/605 MiB); bulk
Vector<unsigned char>.extend_bytes(text,n) builtin used by
String.append/append_repeat (large appends ~39% faster, HPACK
encode loop ~2x); opt-in `--cpu generic|x86-64-v2|x86-64-v3|
x86-64-v4` on both drivers (default remains generic;
x86-64-v3 map ~7-11% faster on the bench host, binaries then
require that CPU level). Killed after measurement: O3 passes,
O1/trimmed pass pipelines (runtime regressions), nounwind
attributes, alwaysinline probe, 4 MiB arena chunk, default
x86-64-v3 (compatibility), stack-allocated alloc (recursion
depth semantics), Vector initial capacity (capacity() is
observable). Checked arithmetic, ownership and panic semantics
unchanged. Not stable/1.0.

## 0.85.0-dev — Structure refactor/restyle (behavior-identical)

No API or behavior change. Every shipped source file is now
under 1,200 lines (machine-checked by tests/structure.py):
std/web/http2.nx split into http2_types/http2_connection/
http2_client behind the http2.nx facade; tools/nix_tool.py
split into the tools/tooling/ package behind the nix_tool.py
facade/CLI; std/py_host.c and src/emit.h split into fragments
included in original order (preprocessed TU unchanged apart
from line markers); tests/test.py, tests/http2_grpc.py and
tests/stdlib_py2.py split with assertions unchanged. Root
demos and project_*.nx stay at root: the module-root import
rule makes moving them unsafe (verified; see STYLE.md).
Not stable/1.0.

## 0.84.0-dev — Debugger/LSP depth

DWARF variable locations under `-g` (params/locals/structs/
closure env captures/fiber closure locals, retainedNodes;
non-debug IR unchanged), gdb print/step proof in tests when gdb
is present. LSP: incremental UTF-16 sync, completion, hover
depth, definition/references/rename/highlight, exact diagnostic
ranges, semantic tokens, workspace/document symbols, range
formatting, signature help. Local VS Code extension manifest +
grammar + language config in editors/vscode/ (no JS client).
State-of-the-art queue item 8; queue complete. Not stable/1.0.

## 0.83.0-dev — Native CI prep (workflows prepared, not yet run)

GitHub Actions CI/release workflows prepared locally; no public
repository exists yet, so nothing has run on GitHub-hosted runners
and native Windows/macOS execution remains owed.
`.github/workflows/ci.yml`: Linux ubuntu-24.04 x LLVM 19.1/17
required gate (serial `make test`, `make selfhost-check`, ccache,
driver artifacts + SHA-256 checksums, least-privilege
`contents: read`, concurrency cancel, timeouts, pinned actions);
experimental `continue-on-error` Windows (windows-2022, MSVC env,
Chocolatey LLVM, MSYS2/MinGW build attempt, `install.ps1` smoke
only if a driver builds) and macOS (macos-14, Xcode SDK, Homebrew
LLVM, labelled build/test attempt) native jobs.
`.github/workflows/release.yml`: `v*` tag trigger, tag-vs-`nx`
version check, full gate, reproducible `release.py` zip +
checksum verification, draft release; GPG signing placeholder
activates only with owner-provisioned `RELEASE_SIGNING_KEY`
secrets, otherwise the draft is labelled unsigned.
`.github/dependabot.yml` keeps action pins current. README badge
placeholders use `OWNER/REPO` (not a live repo). CONTRIBUTING.md
gains the exact owner enable steps and likely first-run
Windows/macOS failures. `tests/ci.py` gates workflow structure.
No language/semantics change. Not stable/1.0.

## 0.82.0-dev — Package registry (local proof)

Pure-NIX registry server on std/web (`projects/registry-server`,
`make nx-registry`): publish/install/download/search/info/yank
endpoints, flat namespace ownership (first publisher owns the
name), bearer tokens stored as SHA-256 hashes only and never
logged, version immutability, yank/unyank by owner only, generated
HTML package docs. Client (`nx publish|install|search|info|yank|
register|keygen|mirror-export|mirror-import|registry-docs|
registry-serve`, dispatched to `tools/registry.py` so the launcher
stays network-free): Ed25519-signed canonical envelopes (pure-Python
RFC 8032, OpenSSL cross-checked in tests; server stores but does
not verify, every install/cache/mirror read verifies checksum +
signature), deterministic backtracking semver resolver (`^ ~ >=
<= =` comparator ranges, npm-style prerelease rule, conflicts name
both constraints and requirers), format-2 lock registry pins
(envelope SHA-256/signature/public key/yanked) verified by
`nx lock --locked`, `nx-native` and `nx install --locked`, yank
policy (new resolves exclude yanked, lockfile installs warn),
content-addressed cache with corruption rejection, offline mirror
export/import/install, generated Markdown docs. Manifest gains
optional `description`; versions/constraints gain prereleases in
client, launcher and native metadata tool alike. No public
registry/domain/TLS yet (owner-to-fill). See PACKAGES.md,
`tests/registry.py`. Not stable/1.0.

## 0.81.0-dev — Completeness: aggregate ABI, HTTP/2, gRPC/protobuf, MySQL

Aggregate struct-by-value C ABI coercion on SysV/AAPCS64/Win64/
RISC-V/AAPCS32 (library-mode rejection removed; executed vs C both
directions x86-64, qemu aarch64/riscv64/armv7, Wine Win64; macOS
compile-only). Pure-NIX HTTP/2 client+server (HPACK incl. Huffman,
multiplexing, flow control; h2c loopback + curl/nghttp2 interop;
TLS ALPN not claimed — ssl seam has no ALPN). Pure-NIX protobuf
wire format + .proto codegen subset; gRPC unary/streaming over
HTTP/2 loopback (real-gRPC interop not run: no grpc/protoc in VM).
Pure-NIX MySQL wire protocol (native + caching_sha2 fast auth,
prepared statements, pool; fake-server proof, no live mysqld;
non-TLS RSA full auth labelled unimplemented). Not stable/1.0.

## 0.80.0-dev — Panic UX

Bare `llvm.trap`/SIGILL failure UX replaced by panics:
reason, statement-granular source `file:line:col`, function,
optional fiber task id/name, and an embedded-symbol-table
backtrace (`NIX_BACKTRACE=0/1/full`, 16/64 frames) on stderr,
exit 101, no unwinding (destructors/`defer`/`atexit` do not
run; stdio flushed). New terminal `panic`/`unreachable` and
`assert` statements with string/f-string messages (assert
message evaluated only on failure), reserved names, and the
unmangled `nix_panic_handler` hook (hosted observer;
freestanding reporting/halt point, demo kernel UART + `wfi`).
`spawn_named`/`set_name` task names, std/web supervisor logs
exit 101 with the panic reason on inherited worker stderr,
Option/Result unwrap and String/sync helpers panic with
named messages. C seed mirrors format/exit/toggle/hook/
statements (f-string messages frontend-only). Non-panic path
unchanged (same conditional branch to a cold block);
panic-free programs emit no panic runtime. Breaking: exit
132/SIGILL becomes 101 with stderr output (MIGRATION.md).
Also fixed: AsyncChannel recv/try_recv payload slot moved to
the seam allocator — the old slice-descriptor zeroing via
ptr_write was optimizer-visible UB and double-freed at -O2
under 0.80 codegen when two recv results were held.
Not stable/1.0.

## 0.79.0-dev — Send/Sync proof

Thread-safety type proof in the Rust direction, fitted to the
existing frontend: `Send`/`Sync` marker traits auto-derived
field-by-field for structs/classes (storage element and base
included), enums, generics, `Vector`/`Option`/`Result`/
`HashMap`/`String`, and closure captures; legacy `string` is
neither (untracked raw view). `T: Send` / `T: Sync` bounds
checked at instantiation; fiber spawn, channel payloads both
directions and thread spawn require `Send`; shared-borrow
`Sync` through bounds and capture derivation; named closure
types declare `closure [mut|once] [send] [sync]` markers with
captures checked at erasure. Explicit overrides only:
`unsafe impl Send/Sync` (unsafe required, one per type/trait,
listed by `--audit-send-sync`, lint L011) and negative
`impl<T> !Send/!Sync`. New `std/sync.nx`: `Mutex<T>`,
`RwLock<T>`, `AtomicLong`, `AtomicBool`, `Arc<T>` (Sync
interior mutability over seam lock/atomic primitives, 12 new
`nx2_*` seam functions), `Rc<T>`/`Local<T>`/`RawPtr<T>`
(!Send+!Sync), `Cell<T>`/`RefCell<T>` (!Sync),
`assert_send`/`assert_sync`. Diagnostics name the boundary and
the offending field/capture/type argument; adversarial race
programs (Rc into spawn/channel, Arc<Cell> shared, string
payload, unmarked closure spawn) are compile errors in
`tests/send_sync.py`, with a TSan corpus over OS threads.
Existing std/web/async/threading classified/annotated (plus `AsyncChannel.clone()` for sharing move-only-payload channels);
behavior change is only rejecting racy boundary crossings
(MIGRATION.md). Frontend-only (seed rejects, SEMANTICS
S6.12/S9); seed binding guard raised. Not Rust-class safety
overall, not stable/1.0.

## 0.78.0-dev — Async fibers

Stackful cooperative tasks (`std/async.nx`): spawn `closure
once` jobs on mmap stacks with guard pages, FIFO scheduler on
one OS thread (x86_64 asm context switch measured ~67 ns,
ucontext fallback on other Linux architectures; Windows/macOS
labelled -ENOSYS), yield/sleep, typed bounded and rendezvous
channels with backpressure, multi-way receive select with
timeout arm and rotating fairness, structured `AsyncScope`
join/cancel/timeout, cooperative cancellation observed at
await points with defer/destructor cleanup exactly once, epoll
fd await, deadlock detection. No new spawn syntax (closure
capture rules are the escape rules); new unsafe `addr_of`
intrinsic (reserved, frontend-only). Trap/guard fault in a
task kills the process — in-process isolation not claimed.
Tests `tests/async.py`, example `examples/async.nx`, benchmark
`tests/bench_async.py`. Not stable/1.0.

## 0.77.0-dev — Closures

Named erased Fn/FnMut/FnOnce closure types (fat value, one heap
environment, deterministic cleanup exactly once) and inferred
environment literals (inline, no allocation, direct call) with
explicit typed `copy`/`move`/`borrow`/`borrow_mut`/`rec`
captures; borrow escape and borrow_mut aliasing diagnostics;
nested closures, generic capture/apply, recursion, heterogeneous
`Vector`/field storage. Frontend-only (seed S9). Tests in
`tests/closures.py`, example `examples/closures.nx`, benchmark
`tests/bench_closures.py`. Not stable/1.0.

## 0.76.0-dev — Python print/string/list

Python-style variadic `print` with `sep`/`end`/`file`/`flush`
(seed mirrored, single-argument IR parity), f-strings with format
specs (frontend-only, seed S9; plain strings never interpolate),
Python `String` method set + legacy `str_*` wrappers, Python
`Vector` list methods (`remove_value`/`index`=-1 documented),
string ordered comparison, record ordered operators. Golden
tests vs CPython in `tests/python_print.py`. Reserved extern
names extended (fputs/fprintf/fflush/snprintf/stdout/stderr/
memset); clone/copy on move-only element vectors rejected.
Not stable/1.0.

## 0.75.0-dev — Senior refactor review

Behavior-preserving extraction of the three L009-allowlisted
frontend functions into named helpers: definition 220 -> 111
lines, statement 211 -> 73, primary 124 -> 89; L009 allowlist
now empty, lint corpus clean. Multi-value helper returns use
small structs (DefinitionHeader/DefinitionParams); no new
global state (definition is reentrant). Parity vs 0.74
examples+std 83 files 0 IR/diagnostic diffs after each
extraction; full serial make test (LLVM 19.1.1) 8,924 PASS
(8,923 + 1 docs history-page check), 1 skipped (gdb absent),
0 warnings; selfhost byte-identical; upgrade+recovery from
0.74 working. Debt audit recorded in the tranche report:
seed/frontend duplication, std/py duplicate helpers,
string-backed tables/Nui lists, trusted-length, and long
functions outside the lint corpus evaluated and left with
documented reasons. No semantics/API/dependency change.
Not stable/1.0.

## 0.74.0-dev — Hardening

Documented LLVM backends restored user-locally and re-gated:
full serial make test 8,923 PASS, 1 skipped (gdb absent) on
LLVM 17.0.6 and on LLVM 19.1.1 (19.1 run pieced after a
version-pin stop at release suite, remainder serial same
tree), 0 warnings, selfhost byte-identical both, parity vs
0.73 examples+std 83 files 0 diffs, upgrade+recovery from
0.73 working. Makefile LLVM selection 19.1 -> 17 -> 20.1.
Windows Win32 seam implemented (Winsock/poll/WSAPoll reactor/
threading/fs; ssl/sqlite/compression/subprocess labelled
ENOSYS), Wine corpus + JSON PE + seam TCP echo/thread harness
(platforms 61/61); native Windows not claimed. macOS:
canonical errno normalization, kqueue reactor, lzma/SSL
labelled unavailable, getentropy chunking, stub-SDK Apple
branch syntax checks; execution still owed. Seed
open_memstream replaced (portable tmpfile memstream; full
Windows seed build still not proven). Flake fixes: TSan
mapping retry, Wine retry/timeout-as-failure, make relock +
release stale-lock preflight. Guard diagnostics name split
fix; lint L010 trusted-length. Not stable/1.0.

## 0.73.0-dev — Frontend split + clean code

bootstrap/frontend.nx (5,668 lines) split into seven layered
modules imported in original order by a 20-line facade:
frontend_core/types/records/ownership/expr/stmt/program, each
<1,200 lines, acyclic, interface headers, machine-checked in
tests/modules.py. Behavior-identical: parity vs 0.72 examples+std
83 files 0 IR/diagnostic diffs, selfhost byte-identical.
Dead code removed (skip_fields, binding_id_of). Lint L008 file
size + L009 function size; L001 no longer flags static/global
module state. No semantics/codegen change. Not stable/1.0.

## 0.72.0-dev — Kernel tranche

Demo kernel projects/nix-kernel (aarch64 qemu virt): pure-NIX
UART shell, identity paging, page allocator + bump heap,
GICv2+timer IRQ tick, 3-task cooperative scheduler with real
stack switching; minimal asm glue labelled. Language:
mmio 8/64 widths, asm whitelist barriers (wfi/dsb/dmb/isb,
cli/sti/hlt), string_addr. KERNEL.md honest limits.
Not stable/1.0.

## 0.71.0-dev — Nui completion

Remaining ~72 component kinds: file dialogs, editable grid
(multi-select/pinning), editor find/replace/minimap/multi-cursor,
zoomable/crosshair charts, kanban/node editing, streaming chat,
full emoji picker, clipboard/IME/a11y/HiDPI subsets, Arabic
shaping/bidi basics, Windows/macOS platform seams
(cross-compile checked, native execution not claimed).
About 210 kinds total. Examples nui-complete/nui-editor2/
nui-files. Not stable/1.0.

## 0.70.0-dev — Documentation stage

Reference + beginner handbook + developer handbook +
interactive explanations in `docs/`; every example
compiler-checked (`tests/docs_examples.py`). Website and
interactive tutorial updated locally. Not stable/1.0.

## 0.69.0-dev — Python-named stdlib tier 3

28 more `std/py/` modules (decimal/fractions/calendar/locale/
gettext/textwrap/difflib/pprint/operator/enum/dataclasses/
typing/contextlib/unittest/xml/html/email, pure-NIX AES/
ChaCha20-Poly1305/HKDF/Fernet, bz2/lzma seam, asyncio subset,
websockets client, safe pickle subset, weakref, ctypes
mapping). ~69/212 CPython public module names covered.
tests/stdlib_py3.py golden vs CPython + vectors + loopback.

## 0.68.0-dev — Backend framework (Go replacement tranche)

`std/web/` pure-NIX framework: epoll reactor + SO_REUSEPORT
workers + supervisor fault isolation and recycling, router/
middleware/JSON/sessions/multipart/static/gzip/WebSockets/SSE,
tasks/channels/context, PostgreSQL + Redis pure-NIX wire
clients with pooling and migrations. Concurrency spike and
Go load-test proof in WEB.md. Module cap 32 -> 64.

## 0.67.0-dev — Python-named stdlib tier 2 (system/network)

Post-roadmap: 25 more `std/py/` modules with Python names and
behavior, exceptions as `Result`/`Option`: socket (TCP/UDP,
timeouts, DNS), ssl (OpenSSL seam labelled, verification on by
default, SNI/hostname check, client+server), http_client,
http_server, urllib_request (HTTP/1.1, chunked, keep-alive,
redirects), subprocess (argv array, never a shell, capture,
timeout kills process group), threading (Thread/Lock/RLock/
Event/Semaphore/Condition; target is a plain function taking an
index — no closures), queue, logging, argparse, configparser,
sqlite3 (libsqlite3 seam labelled, parameterized queries only),
zipfile/tarfile/gzip/zlib (pure-NIX containers, zlib seam for
deflate), shutil, glob, fnmatch, tempfile, uuid, secrets, hmac,
smtplib (STARTTLS, AUTH LOGIN/PLAIN, dot-stuffing), ftplib
(passive transfers). Protocol/format logic is pure NIX; the only
C is the tier-2 host seam `std/py_host.c` (116 `nx2_*` entry
points, OS/library calls only, audit in STDLIB.md), linked
(`-lssl -lsqlite3 -lz -pthread`) only into programs using a seam
module. Frontend-only/hosted-only; seed rejects tier 2. Linux
executed; Windows seam is ENOSYS stubs, macOS SSL unavailable
(OpenSSL not in Apple SDK), both labelled in STDLIB.md. Proof:
`tests/stdlib_py2.py` in `make test` — golden vs CPython, live
loopback TCP/UDP/HTTP/HTTPS (self-signed, verify modes)/SMTP/
FTP, sqlite/zip/tar/gzip interop both directions, subprocess
capture/timeout, malformed-HTTP fuzz, heap-audit zero. No
semantics change; no breaking change.

## 0.66.0-dev — Pure-NIX Nui phase 4 + clean-code module split

Post-roadmap: `std/nui/nui.nx` (5,573 lines) split into layered
modules by responsibility (core/basics/overlays/inputs/
navigation/data/charts/code/planning + new chrome/conversation/
devtools/creative), each under 1,200 lines, acyclic imports,
documented layer interfaces, behavior-identical deterministic
render hashes; STYLE.md added (naming, size caps, patterns:
RAII, Result/Option, immediate mode, table-driven data, state
machines, facade) with machine checks in tests/nui.py. New
components (+51, about 138 kinds): conversation/AI (chat
bubble/message, composer, comment, reasoning/tool-call cards,
agent plan, sources/citations, voice recorder/note/session —
drawn UI only, no audio), devtools (trace, network waterfall,
flame graph, dependency/commit graphs, CI pipeline, test
explorer, regex tester via std/py re, query builder, hex
viewer), creative/instruments (knob, fader, gradient/range/step
sliders, palette strip, aspect picker, seed field, dot-matrix
chart/display, annotation, event track, readout, treemap,
sankey, multi-series) and chrome basics (money field, shortcut
recorder, dropzone, date range, split/toggle buttons, menu/
tool/status bars, document tabs, docking, guided tour, canvas
2D API). Examples projects/nui-chat, nui-devtools,
nui-gallery2. No new externs (audit unchanged, machine-checked).
Frontend-only (seed S9). Frontend split remains a separate
later tranche.

## 0.65.0-dev — Pure-NIX Nui port, phase 3 (renamed from CUI)

Post-roadmap: data (table sort/select, virtualized data grid
with filter/sort-cache/column resize, tree table, list, file
browser over std/py os listings, description list, timeline,
stat card, avatar/group, empty state, skeleton, spinner,
divider, carousel), charts (line/area/bar/donut/pie/sparkline/
gauge/candlestick/heatmap/scatter/radar/funnel, hover
tooltips, pure-NIX trig), code/text (code block/editor with
selection, LCS diff, markdown subset, JSON viewer, log
console, terminal) and planning (kanban drag, month/week
calendars, gantt, node editor subset) in `std/nui/nui.nx` —
about 87 component kinds. Examples projects/nui-dashboard,
nui-data (2,000-row grid), nui-code. Dashboard frame
12.67 ms, gallery frame 5.50 ms. No new externs (audit
unchanged). Frontend-only (seed S9).

## 0.64.0-dev — Pure-NIX CUI port, phase 2

Post-roadmap: inputs (text area, number/search fields, select,
combobox, multi-select, tags, segmented, stepper, rating, OTP),
pickers (date/time/color/emoji subset), navigation/overlays
(tabs, sidebar, breadcrumb, pagination, accordion, tree, menu,
context menu, command palette, popover, sheet, toast, alert,
dialog close affordances) in `std/cui/cui.nx`; deferred overlay
machinery; option lists newline-encoded, multi/tags state as
strings. Renderer performance: span fills, band culling, glyph
alpha cache, shadow bands — gallery frame about 34 ms -> about
7 ms, pixel-identical except shadow band rounding (CUI.md).
Examples projects/cui-gallery (light+dark) and
projects/cui-settings. `CuiInput.mouse_right_pressed` added
(X11 button 3). No new externs. Frontend-only (seed S9).

## 0.63.0-dev — Pure-NIX CUI port, phase 1

Post-roadmap: `std/cui/*.nx` (CUI.md, tests/cui.py) — a
port/reimplementation of the CUI immediate-mode UI design
(yappologistic/CUI, MIT) purely in NIX, not bindings. Context,
layout, input/focus, spring animation, light/dark themes +
accents, software renderer (rounded rects/borders/shadows,
scaled embedded-Inter text, clipping, PNG/PPM), components:
heading/text/secondary/label/paragraph, button variants, icon
button (12 vector icons), toggle, checkbox, radio, slider,
progress, badge, tag, separator, card, tooltip, dialog, scroll
region, text field. X11 window/event/presentation seam via
externs only (run-length fills, double-buffered pixmap);
headless deterministic rendering. Examples projects/cui-hello
and projects/cui-todo. `nx` launcher stages `std/` recursively.
Frontend-only (seed S9). No breaking change.

## 0.62.0-dev — Python-named standard library tier 1

Post-roadmap: `std/py/*.nx` (STDLIB.md, tests/stdlib_py.py) — os,
sys, pathlib, io, math, random (CPython-compatible MT19937),
time, datetime, json (full parse/serialize on String), re
(backtracking subset), string, collections, itertools, functools,
hashlib (pure-NIX SHA-256/512/1, MD5, HMAC, PBKDF2), base64,
urllib_parse, csv, struct, array, heapq, bisect, statistics.
Python names/behavior, NIX typed semantics; exceptions become
Result/Option. `std:` imports accept subdirectories/underscores
(`std:py/json`); `Result.take/take_err` and `Vector.clone` added.
Hosted-only, frontend-only (seed S9). No breaking change.

## 0.61.0-dev — owned length-carrying String

Post-roadmap: `std/string.nx` move-only `String` beside legacy
`string` (SEMANTICS S6.9, tests/strings.py). Text kernel
616.9 ms/358.7 MiB -> 2.6 ms/11.5 MiB (0.84x C). No breaking
change; old programs IR-identical. Frontend-only (seed S9).

## 0.60.0-dev — P2 item 5: reference, policy, licensing, shipped project+library

Versioned LANGUAGE.md (examples machine-checked), COMPATIBILITY.md,
MIGRATION.md, SECURITY.md, MAINTENANCE.md, CONTRIBUTING.md;
GPL-2.0-only + runtime exception (LICENSE,
LICENSE-RUNTIME-EXCEPTION, NOTICE, SPDX headers); real systems
project projects/ta-engine and C-facing library projects/nixstats
built, run and golden-checked in make test. No semantics change;
default IR byte-identical to 0.59. Roadmap 15/15 complete.

## 0.59.0-dev

Official logo adoption. No code or semantics change; default Linux output is byte-identical to 0.58. The NIX-01 abstract-N mark (black `#000000` and white `#FFFFFF` variants, SVG + 2048x2048 transparent PNG) lives in `assets/` as `nix-logo-black.svg/png` and `nix-logo-white.svg/png`, adopted 18 Dec 2026 from `NIX-01-Logos.zip` (SHA-256 `32ffe76a3bcb15bd15cc91c2a46a9726a40fd709b4b90606a37313fe1754473d`). Generated favicon sizes (`favicon-16/32/48.png`, `apple-touch-icon.png` 180, `icon-192.png`, `icon-512.png`, `favicon.ico`) are produced deterministically from the 2048 master by `tools/make_assets.py` (Pillow LANCZOS downscale). Small-size check: the diagonal channel survives at 16px (one-pixel white diagonal), the mark is clearly recognisable at 32px and above, and the corner points soften below 32px.

## 0.58.0-dev

P2 item 4 (macOS / Windows host support), tested in `tests/platforms.py`. No semantics change; default Linux output is byte-identical to 0.57. New targets `windows` (`x86_64-pc-windows-gnu`), `macos` (`x86_64-apple-darwin`) and `macos-arm64` (`arm64-apple-darwin`) are accepted by the driver, the C seed, and the `targets=` package field. The windows-gnu (mingw) triple is used rather than windows-msvc: the Win64 calling convention is identical, and mingw is the toolchain that can be obtained and verified here; no MSVC link evidence is claimed.

## 0.57.0-dev

P2 item 3 (formatter, lint, language server, generated API docs, source-level debug information, debugger integration), tested in `tests/tooling.py`. No semantics change; codegen changes only under the opt-in `-g` flag, and default IR is byte-identical to 0.56 (parity over examples+bench: 63 IR identical, 12 both-reject). Tooling (`fmt`/`lint`/`doc`/`lsp`) is Python in `tools/nix_tool.py`, invoked through the `nx` launcher, which is already the Python project/tool driver; the compiler itself stays NIX. Tooling is not part of the C seed.

## 0.56.0-dev

P2 item 2 (packages / reproducible releases), no semantics or codegen change. Package compatibility, cache invalidation, dependency provenance, reproducible release artifacts and offline builds from empty caches are defined and tested in `tests/packages.py`.

## 0.55.0-dev

P2 item 1 (compiler modularization / bridge reduction), no semantics or codegen change. Two modules were extracted from `bootstrap/frontend.nx` (6,328 -> 5,436 lines) behind documented interface contracts in their headers, exercised directly by `tests/modules.py` in `make test`: `bootstrap/tables.nx` (828 lines, hash-bucketed declaration tables; `X_bucket(key,entry)` prepend/return contract, deterministic `table_hash`) and `bootstrap/diag.nx` (84 lines, diagnostics formatting plus pure text helpers; the frontend provides `source`/`source_size`/`combined`/`directory`). Bridge mode decoding moved from C to `bootstrap/commands.nx`: `bridge_finish` now takes explicit kind (0=asm, 1=obj, 2=link) and threads/tracked/host flags. `bootstrap/ir_object.c` was merged into `bootstrap/bridge.c` behind `IR_OBJECT_MAIN` (one less C file; bridge+ir-object 104 -> 102 lines). Moving IR accumulation itself from the C bridge into NIX was implemented, measured at +118MiB self-build peak RSS (arena-retained concat intermediates), and rejected; the C realloc buffer stays. Upgrade window is 0.48+ (see above).

## 0.54.0-dev

### P1 item 5: measurement vs C (P1 complete)

## 0.53.0-dev

### P1 item 4: allocator/race audit + move-only collections

## 0.52.0-dev

### P1 item 3: cross-execution and freestanding boot test

## 0.51.0-dev

### P1 item 2: ABI fixtures per target

## 0.50.0-dev

### P1 tranche 1: normative semantics

## 0.49.0-dev

### P0.5 adversarial testing

## 0.48.0-dev

### Dense-input compile time

## 0.47.0-dev

### Dense-input memory scaling and resource guard

## 0.46.0-dev

### Combined source cap raised to 1 MiB

## 0.45.0-dev

### Precise lifetimes (P0.3): implicit slice shortening

## 0.44.0-dev

### Vector growth and reserve

## 0.43.0-dev

### Tail-call-friendly emission: accumulator recursion and tail calls

## 0.42.0-dev

### P0.2 migration complete: identities are the only local state

## 0.41.0-dev

### Stable binding identities and explicit CFG (P0.2, oracle preserved)

## 0.40.0-dev

### Ownership across loop back edges (P0.1)

## 0.39.0-dev

See README.md and BUILDING.md for current features and build instructions. Older sections below are historical snapshots.
