# Trusted base and proof policy (R5 enumeration, 28 Dec 2026)

Everything below is trusted until proved. There is **no
CompCert-style verified-compiler claim**: R1-R4 prove a core
semantics, its soundness, differential correspondence, and a
translation-validation checker for a model IR; F1 adds a
proved recognizer over a real-IR fragment (below). The path from
real frontend output to a running binary crosses every row of
this table. Sizes measured on this tree 28 Dec 2026
(evidence/rocq-r5/inventory.json, rerunnable counts in
THEOREMS.md R5). "Evidence" is what supports trusting the row
today; "if wrong" is the failure mode; "path" is the
mitigation/replacement route, not a promise.

## Compiler pipeline

| Component | Trusted for | Size | Evidence | If wrong | Path |
|---|---|---|---|---|---|
| Frontend `bootstrap/*.nx` (lexer/parser/checker/lowering) | Emitting IR that means what the source means; enforcing ownership/must-use/Send-Sync | 32 files, 18,298 LOC | R3 differential 4,040 programs 0 mismatches; R4 real-IR shape 200/200; F1 proved recognizer (RealIR.v check_real_sound) run per program on actual frontend output: 500/500 accepted, outcomes equal, 1000/1000 textual mutants rejected (straight-line int fragment); self-host stage2=stage3 byte-identical | Silent miscompilation outside the F1 fragment (if/while, functions, strings, generics, floats, identity-literal strength reduction rejected not proved); no proof frontend code emits emit_prog in general | Extend fragment (CFG if/while F2), proved parser/checker over real IR text replacing trusted translator, checker in shipped pipeline default |
| F1 Python translator `formal/rocq/differential/f1_refine.py` + `f1_ir_translate.py` + `tools/check_ir.py` | Translating real IR text to rinstr terms faithfully (register/slot canonicalization, panic-block reason resolution) | 950 + 651 + 119 LOC Python | Round-trip canonical re-emission 2000/2000; mutants must translate and differ; unknown instruction = error counted (0 in runs); negative control caught | Translator could map wrong IR to accepted rinstr, voiding per-program verdict | Item 28-F: proved canonical IR parser (F2 parse_ir_text) composed with proved recognizer (proved_ir_parser_pipeline) removes the translator from that fragment; real frontend emitting canonical form + LLVM text remain differential/trusted |
| C seed compiler `nixc` + `src/*.c,*.h` | Bootstrapping the frontend; recovery seed | src 29 files 4,591 LOC; nixc binary 739,144 B | Self-host fixpoint: seed-built and self-built compilers agree byte-identically on stage2/stage3 | A seed bug/backdoor (Thompson) propagates into every self-built binary undetectably by self-hosting alone | Diverse double-compiling; shrink seed; eventual verified seed is out of scope |
| C bridge/host seam `bootstrap/bridge.c`, `libc_link.c`, `std/host.c`, `std/host/*.inc` | Runtime services the frontend/std call: linking, panic backtrace, float formatting, host syscalls | bridge.c 995 + libc_link.c 950 + host.c 510 + float.inc 1,225 LOC | Phase 1-6 gates; R5 seam checks: overflow panic exit 101 with location, allocation-failure panic exit 101 (no segfault) under 16 MiB vsize cap, evidence/rocq-r5/seam/ | Wrong syscall/link/panic behaviour; memory unsafety in C is outside every model | Move seam code to Nox where feasible; audit; sanitizer gates (ASan/TSan controls Phase 1) |
| LLVM IR→object (libLLVM dlopened lazily) | Optimisation + code generation preserve IR semantics | External; driver 0.122.0 reports LLVM 19.1.1; 17.0.6 also verified; selection pinned 19.1/17/20.1, never silently newer (Makefile) | LLVM 17 full-suite run found+fixed memmove-decl bug (Phase 5); O0/O2 differential gates; translation validation subset (N14 partial) | Miscompilation of correct IR; undefined-behaviour exploitation of poison/undef | Per-program TV on real IR; alive2-style checks; CompCert-class backend is explicitly not claimed |
| Linker GNU ld 2.42 + crt/libc startup | Relocation, PLT/GOT, TLS, init order | External system | Reproducible source zip byte-identical (Phase 6); app binary identical across paths; compiler binary differs only by DWARF build path | Wrong binary from correct objects | Reproducibility checks per release; alternative linker cross-check |
| `nx` driver (Python) | Project build orchestration, locking | 67,509 B Python script | Phase 4: 19 locked projects, offline build in net namespace, stale locks rejected | Builds wrong inputs silently | Lock verification (present); eventual Nox-native driver |

## Runtime

| Component | Trusted for | Size | Evidence | If wrong | Path |
|---|---|---|---|---|---|
| Allocator/arena (in generated code + bridge) | Allocation returns usable memory or fails cleanly; no double-free/use-after-free in safe code | Part of frontend codegen + std/arena.nx; not separately bounded | R5 seam: 2,000,001-element vector ok; under 16/12 MiB vsize cap, `panic: allocation failure` exit 101 at std/vector.nx push, no crash; alloc_race gate 65 (Phase 0/6) | Heap corruption breaks every safety theorem's assumptions | Allocator model in Coq (not done); ASan gates; audit-heap mode exists |
| Scheduler/concurrency `std/async.nx`, `std/sync.nx`, threads | Spawn/join/cancel/wakeup discipline; no lost wakeup; data-race freedom for Sync types | async.nx 949 + sync.nx 672 LOC (of std 225 files, 99,069 LOC) | R5 Concurrency.v: abstract state discipline proved (below); send_sync gate 56/0; concurrency gate 22/0; TSan controls fire (Phase 1) | Lost wakeup = hang; race = nondeterministic corruption; fairness not proved | Model is state-level only; work-stealing/timers/reactor/OS threads remain trusted; fairness assumption must be stated per use |
| libc (glibc, Ubuntu 24.04) | Syscall wrappers, malloc, pthread, dlopen | External; hello binary links only libc.so.6 + ld-linux (ldd, R5 seam) | ABI gate 537/0 skipped (Phase 0); wine failures are environment, labelled | Any libc bug is inherited | musl/freestanding targets exist; shrink surface |
| libm | Float functions within stated ULP | External, linked only when math referenced (bridge.c) | Phase 2: 16 bit-exact FP edge cases + 18 libm samples worst 0 ULP x86-64; p6_numeric 2,059/0 (not redone in R5) | Wrong float results beyond ULP bound | Per-function ULP table; pure-Nox implementations where claimed |
| OpenSSL libssl/libcrypto 3 | TLS + crypto primitives where used | External system, linked only for users (bridge mask) | Local OpenSSL differential + fake ACME run (item29_tls_acme.py, S6.17 scoped); public CA/live ACME not run; crypto unaudited | Broken confidentiality/integrity | Audit-gated; no production-crypto claim |
| SQLite 3, zlib, bzip2, XZ, Brotli, Zstd | Storage/compression correctness | External system libs, masked linking | Phase 3 data profile: capped zlib vs Python oracle ok, SQLite rollback verified | Data corruption | Caps + oracles (present); pure-Nox codecs where claimed |
| Argon2 libargon2.so.1 (dlopened) | Password hashing; absence must be err 38, not loader death | External, dlopened since Phase 1 fix | Masked-library test: available false, hash_err 38, exit 0 | Auth weakness if wrong; crash if hard-linked (fixed) | Keep dlopen contract test in gates |

## Unsafe / FFI obligations (N24; N25 verified Phase 0)

Measured 28 Dec 2026 over shipped `.nx` (comments and
string literals stripped; item 5 per-API audit, evidence
in the mission tree `evidence/item5-unsafe-audit/`,
summary shipped as `evidence/unsafe-audit-item5-20261228.md`).
Scope: `std/` + `bootstrap/` `.nx` sites, with the C seam
(`std/nx_host/*.inc`, `std/host.c`, `std/threads.c`,
`bootstrap/bridge.c`) audited as the implementation of
the extern contract. Examples/tests/projects unsafe
blocks (49) are outside the shipped scope.

As found, then after item 5 fixes:

- `unsafe { }` blocks: **696 as found** (std 682 in 56
  files, bootstrap 14), **699 after fixes** (std 685,
  bootstrap 14; registry-validated context acquires).
  Top files as found: std/async.nx 71 (R5 said 75),
  std/nx/ssl.nx 50, std/sync.nx 45 (R5 said 55),
  std/nui/platform_x11.nx 40, std/profile.nx 39,
  std/nx/math.nx 35.
- `unsafe impl` Send/Sync: **36**, all in std (R5 said
  35; `AsyncSendSelectSet` Send at async.nx was missed).
  Each asserts: concurrent use through this type cannot
  race for payloads meeting the stated bounds. The
  compiler cannot check this. R5 Concurrency.v
  `false_sync_admits_lost_update` proves the concrete
  failure: sharing a Cell-like counter (share_ok = false
  in the model) admits a read/read/write/write
  interleaving ending at 1 where sequential increments
  end at 2. A false unsafe impl re-admits exactly that
  trace. Item 5 audited all 36 bounds; two
  (PyQueue/PyLifoQueue Sync) were sound but undocumented
  at the site.
- `extern` declarations: **552 as found** (std 538,
  bootstrap 14), **553 after fixes** (+3 context-state
  registry, -2 proven-dead X11 declarations removed).
  386 signatures match C seam definitions by arity and
  width class, 2 callback typedefs verified by hand,
  165 have no in-tree C definition by design
  (libc/libm/X11/Win32/GL/mac seam/mini library exports;
  X11 arities cross-checked against system Xlib.h).
  Each asserts: the named symbol exists with the
  declared signature/ABI, argument/return ownership and
  nullability match the declaration, and calling it
  inside `unsafe` preserves the invariants safe code
  relies on. A wrong declaration is memory unsafety
  with no diagnostic. Item 5 found and fixed two wrong
  Win32 declarations (ImmGetCompositionStringA return
  width, GetModuleHandleA empty-string instead of NULL).
- Per-API audit (item 5) classification of all 1,288
  post-fix sites, every site in the evidence table:
  **(a) sound, invariant documented 1,111; (b) sound,
  undocumented at site 110; (c) unsound/risky remaining
  10; (d) dead-in-tree 57.** Bugs found and fixed with
  regression tests: forged `Context.from_state` address
  dereference (now registry-validated, panic not
  segfault), channel payload-size type confusion
  (seam validates size, -EINVAL), `c_format`/`c_printf`
  format/argument mismatch printf UB (seam validates
  conversions against staged kinds), `RwLock.get`
  unguarded copy race, `Context.value` take/replace
  race under Sync, POSIX seam lock/event/sem/cond
  destroy-while-in-use races and double thread join
  (refcount/dying slots, join claim), unbounded
  `NuiX11Buffer.put_byte` raw write, signal-wait
  timeout truncation.
- Remaining trusted obligations (class c and documented
  design remainders, exact locations in the shipped
  summary): same-size channel type confusion via public
  `AsyncChannel.from_id`/`chan_id` FIXED item 28-F
  (per-instantiation payload type tag validated in the
  seam at all 6 transfer sites, -EINVAL on mismatch;
  model chan_forged_same_size_rejected, differential
  tests/item28f_formal.py), checkpoint longjmp CONTAINED
  item 28-F (per-owner checkpoint contexts; cross-fiber,
  cross-thread and post-migration jumps rejected -EINVAL,
  model cp_cross_fiber_rejected/cp_migrated_rejected;
  jumping over same-stack frames holding locks/resources
  remains the documented setjmp caller contract, seam
  cannot detect it), XCreateIC
  variadic declaration (extern + 1 call site; needs a
  variadic extern form or C shim), public raw-handle
  constructors (PySocket/PyTlsSocket/PySslContext/
  sqlite/stream/asyncio; table-validated ids, fd
  forgery is logic-level; needs module-private
  visibility), generation-less handle ABA aliasing,
  Windows seam destroy races (POSIX fixed; Windows
  cross-compile-checked only, not executed),
  single-owner wrapper destroy races (SSL/sqlite/mmap/
  proc/inflate/reactor), destructor-under-lock
  reentrancy obligations. N24 therefore stays
  **partial**: the audit activity is complete and every
  feasible fix landed, but closing N24 needs the design
  changes above, not more auditing.
- Obligation classes: (1) raw-pointer validity/lifetime/
  aliasing inside unsafe blocks; (2) FFI signature/ABI/
  ownership truth; (3) unsafe-impl race-freedom;
  (4) trusted-length/text invariants the checker cannot
  see.

## Proof infrastructure

| Component | Trusted for | Size | Evidence | If wrong | Path |
|---|---|---|---|---|---|
| Coq kernel 8.18.0 (OCaml 4.14.1), extracted locally, dev-only | Checking every proof term | Toolchain 684 MB extracted; theories 5 files (R5) | check.sh: no Admitted/Axiom grep, headline Print Assumptions closed; trivial-theorem provisioning check (R1) | False theorems accepted | Pinned version + hashes (PROVISIONING.md); kernel is small relative to tactics; recheck under Rocq 9 later |
| Coq vm_compute | Evaluating model/checker terms in R3/R4 harnesses | Part of Coq | Differential outcomes cross-checked vs compiled Nox (4,040 + 1,500 programs) | Wrong model outcomes silently matching wrong expectations | Extraction (no OCaml compiler in pinned toolchain); kernel reduction cross-check sample in R6 |
| Python harnesses `formal/rocq/differential/*.py`, tests/ | Generating programs, invoking compiler, comparing outcomes | differential 2 files 1,465 LOC; tests 120 Python files 52,777 LOC; tools 32 files 11,064 LOC | Seeded, rerunnable; negative controls/mutants caught in every tranche | Harness bug masks a real mismatch | Mutant/negative controls (present); harness is evidence tooling, never shipped compiler |
| SEMANTICS.md ↔ mechanization correspondence | Model means what the prose spec says | SEMANTICS S0-S9, 69 clauses mapped (Phase 2 + S7.1c item 28-E/F + S6.25 item 29) | R3 differential; clause map 0 OPEN, S6.17/S8.1 scoped with external evidence owed | Proofs about the wrong language | Clause→proof→test traceability is R6 |
| Model restrictions | Branch/loop joins need equal output contexts; borrow/move captures, move-only elements; generics/classes/floats/closures/strings/vectors/grammar/dedup/channel-tag/checkpoint/TSan fragments modelled item 28-F (Expansion28.v) as labelled subsets, not full-language refinement | Labelled in THEOREMS.md | Negative controls per restriction | Over-reading theorems beyond subset | Expand subset tranche by tranche; label every theorem's subset |

## Axiom / Admitted policy

- `Admitted` is forbidden in checked files. check.sh greps
  for it and fails.
- `Axiom`/`Parameter`/`Hypothesis` at top level are forbidden
  unless listed here with justification. Currently: **none**.
- Classical logic / functional extensionality, if ever needed,
  must be listed here before use, with the theorems depending
  on them enumerated via `Print Assumptions`.
- R1-R5 checked 27-28 Dec 2026: Core.v, Soundness.v,
  Correspondence.v, TranslationValidation.v, Concurrency.v
  compile under Coq 8.18.0, no Admitted/Axiom, headline
  Print Assumptions closed (counts in THEOREMS.md). Any
  future UNCHECKED draft must carry UNCHECKED in its header
  and is never cited as evidence.

## Item 25 addendum (28 Dec 2026, formal expansion A-F)

New theories F2/Checker/Cache/Codegen/Targets/StdTools,
evidence/formal-item25{A,B,C,D,E,F}-20261228.md, suites
tests/item25{a..f}_*.py. A: CFG/functions/identity
literals/strings-vectors-closures subset + proved canonical
IR parser (not LLVM text), 300 genuine/600 mutants.
B: exhaustiveness/usefulness/coherence/narrowing proved,
differential 1116/1116. C: cache hit/seal/canonicalisation/
dropping proved under crypto trusted; real defcache global
renaming currently 0/2 (safe miss, reuse loss, fix owed).
D: bounds/SIMD/asm/HashMap/borrowed-field proved, 69/69.
E: WASM/SPIR-V/embedded/ENOSYS correspondence, unsafe
recount 868/42/618=1528 (+240 unclassified vs item5, N24
partial). F: std contracts/effects/transpiler/safety/WCET
proved in model, differential 117 cases. All Print
Assumptions closed, no Admitted/Axiom. Model-to-implementation
correspondence remains partial/trusted per evidence; this is
not a verified compiler. Traceability labels unchanged
7/22/25/10/3 until clause-level relabelling is audited.
