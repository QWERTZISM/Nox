# R1-R6 theorem inventory

## R1 proved and checked (Coq 8.18.0, theories/Core.v)

22 theorems + 2 lemmas + 11 examples, 766 lines (R2 changed
must-use pending state from bool to a list of obligation
ids), no Admitted/Axiom; 7 headline Print Assumptions
closed. Detail: checked arithmetic/bounds traps,
eval_deterministic, eval_typed (expression
progress+preservation), defer LIFO/exactly-once,
must-use single obligation, ownership dynamic traps,
negative controls. Differential seed 5 programs.

## R2 proved and checked (Coq 8.18.0, theories/Soundness.v)

14 theorems + 8 lemmas + 36 examples, 1565 lines, no
Admitted/Axiom; 11 headline Print Assumptions closed
(18 total with Core.v). Totals: 36 theorems + 10 lemmas
+ 47 examples, 2324 lines.

Statement soundness: o_has_type (ownership state in the
typing context), stmt_typed/step_typed threading
ownership context + must-use obligation list,
eval_o_typed (well-typed expr: typed value or panic
other than PTypeError/PUseAfterMove/PMustUseUnchecked),
exec_sound (progress+preservation through exec incl.
if/while/block: SDone preserves state_wt store typing +
obligation state; SPanicOut reason is never PTypeError,
PUseAfterMove or PMustUseUnchecked; or out of fuel),
exec_no_type_error corollary. Branch/loop joins require
equal output contexts (labelled model restriction).

Static no-use-after-move/drop: not_typed_of_excluded_panic
plus examples use_after_move/double_move/use_after_drop/
double_drop_not_typed, assign_after_move_rejected and
borrow_after_move_rejected (direct inversion: STAssign
needs readable state, STBorrow needs Owned).

Cleanup exactly once generally: run_defers_idempotent,
cleanup_count_occ (occurrence-count preservation),
block_exit_cleanup (normal exit appends exactly the
scope defer stack, LIFO, once), block_panic_no_cleanup
(panic propagates state exactly; no defers run, S0.1),
nested_cleanup_order [3;2;4;1] with NoDup,
nested_panic_no_cleanup, drop_cleanup_once.

Must-use multiple obligations: obligation list in typing
state and machine state; SBlock typed only if inner
obligations end empty. must_use_one_of_two_unchecked
panics dynamically and is not typed; two checked (either
order) typed and runs; check_unknown_obligation_rejected.

Send/Sync (S6.12): mty model (records/closure envs as
binary trees), sendb/syncb checker, derives_send/
derives_sync judgments, derives_send_sound,
derives_sync_sound, send_sync_complete (checker and
derivation agree exactly), sendb_complete,
syncb_complete. Negative controls: Rc (incl. nested in
record/vector), Cell/RefCell not Sync, borrow not Send
but Sync-of-Sync, borrow_mut neither, FnMut closure not
Sync, Fn closure Sync, legacy string neither, RawPtr
neither, param needs bound, Arc/Mutex rules.
unsafe impl Send/Sync has no constructor: excluded,
trusted (TRUSTED_BASE.md).

Subset expansion (expression core, eval_f_typed
progress+preservation: typed value, non-type-error
panic, or out of fuel): named recursive functions via
fuel + signature/defs typing (factorial_120), closures
capturing environment, copy captures only
(closure_capture_42, closure_typed), strings as byte
lists concat/len/eq (string_concat_len), vectors of int
index/push/len bounds-checked (vec_push_index_len,
vec_index_oob_panics). Negative controls:
app_int/concat_int/vec_index_bool/call_unknown not typed.
Deferred/labelled partial: borrow/move captures,
FnMut/FnOnce closure state, string ordering/
interpolation, move-only collection elements, generics/
classes, floats, fibers/concurrency semantics.

Differential: differential/ 11 Nox programs vs compiled
Nox, 11/11 PASS (5 R1 + fact 120, closure/string/vector,
nested defer order 9/3/2/4/1/7, must-use two checked,
must-use one-of-two build rejected, use-after-move build
rejected).

## R3 proved and checked (Coq 8.18.0, theories/Correspondence.v)

8 theorems + 3 lemmas, 235 lines, no Admitted/Axiom;
4 headline Print Assumptions closed (22 total with
Core.v/Soundness.v). Totals: 44 theorems + 13 lemmas +
47 examples, 2566 lines.

Observable-outcome encoders with injectivity proofs
(reason_code_injective, enc_outcome_injective,
enc_s_outcome_status/panic_reason/observable,
enc_fval_injective_nonclos): equal encodings imply equal
model outcomes, so harness PASS cannot hide an outcome
difference. Closure values encode as tag only (labelled
non-injective; closure identity not observable).

Reference correspondence differential
(differential/r3_differential.py, seeded, rerunnable):
model outcomes computed by Coq vm_compute over the proved
eval/exec/eval_f/sendb/syncb on generated terms (Python
generates terms and Nox source only, never outcomes).
Extraction NOT used: no OCaml compiler in the pinned
local Coq 8.18 toolchain; model execution is Coq
vm_compute (trusted Coq kernel/VM, TRUSTED_BASE.md).

Full run seed 20261227: 4040 programs/verdicts, 0
mismatches, 178s: expressions 2000 (1101 batched
non-panic, 899 panic built/run individually, panic reason
via stderr + exit 101), statements 800 (210 batched, 590
panic individual; print trace and defer cleanup order as
split subsequences, interleaving not claimed), fexpr 600
(recursive calls, closures, strings, vectors; 550
batched, 50 panic), Send/Sync 240 types x 2 verdicts
(250 accept, 230 reject, frontend check vs sendb/syncb),
ownership/must-use rejection 160/160 (model dynamic
PUseAfterMove/PMustUseUnchecked vs frontend static
rejection with diagnostic needle). Second seed 777 at
quarter scale: 1010, 0 mismatches. Negative control:
mutated expectation caught. Raw results:
evidence/rocq-r3/results.json (+ seed777).

Mismatch triage during scale-up (all resolved, final 0):
1 model bug found and fixed in Soundness.v: RwLock Sync
requires payload Send+Sync (frontend rejects
RwLock<RefCell<T>> as Sync); earlier lumped Mutex rule
was wrong, syncb/DYSRwLock corrected, proofs rechecked.
Subset boundaries labelled: literal-only arithmetic
promotes to i64 in Nox (model i32 needs int-typed
variables in translation); vector index/length and
string len return i64; branch/loop bodies are lexical
defer scopes (SBlock model-side); statements after
panic() are unreachable-rejected (conditional panic in
translation); vector variable-index is move-only
rejected (fixed arrays used). Generator bugs fixed:
closure capture env binding, Result payload expression
evaluation. Excluded from generated Send/Sync Nox
mapping (R2 examples only): MRecord, MBorrow,
MBorrowMut, MClosure, MParam, MUnit.

## R4 proved and checked (Coq 8.18.0, theories/TranslationValidation.v)

23 theorems + 16 lemmas + 9 examples, 1048 lines, no
Admitted/Axiom; 8 headline Print Assumptions closed
(30 total). Totals: 67 theorems + 29 lemmas + 56
examples, 3614 lines.

Verified translation-validation checker (labelled
intermediate): target model IR (texpr/tstmt, teval/texec)
with checked ops + trap branches, guarded division,
bounds-checked indexing, explicit defer cleanup insertion
at block exit, must-use obligation state carried as in
source. check_expr/check_stmt/check_prog decidable
structural checker. check_expr_sound and headline
check_prog_sound: checker acceptance implies identical
observable outcomes (final state incl. trace/cleanup
order, panic reason and state, out-of-fuel state) for
every fuel/initial state; check_*_observable corollaries
via R3 encoders. Completeness: check_expr_lower /
check_stmt_lower / check_prog_lower (model lowering
always accepted), hence lower_expr_correct /
lower_prog_correct simulation/refinement for model
lowering of the subset. Checker sound but incomplete by
design (checker_incomplete_by_design: constant-folded
target rejected); completeness claimed only for model
lowering + literal elision.

Bounds-check elimination: elided_index_correct_under_
precondition (elided form = checked_index exactly under
0<=i<len, against bounds_elision_safe/checked_index),
elided_index_counterexample_outside (both sides: checked
panics, elided silently reads default/in-range element),
check_elided_literal_in_range / _out_of_range /
check_elided_nonliteral_rejected: checker accepts
TIndexElided exactly for literal index proved in range.
elided_unchecked_same_semantics: elision vs dropped check
differ only in the checker precondition.

Mutant lowerings are target-IR constructors, always
rejected (check_wrapping_add/sub/mul_rejected,
check_unchecked_index_rejected,
check_swallowed_panic_rejected,
check_block_no_cleanup_rejected,
check_block_fifo_cleanup_rejected,
check_panic_swallowed_rejected) and shown to change
semantics on concrete inputs (mutant_*_differs examples:
wrapping i32_max+1, unchecked index OOB, swallowed
overflow, dropped cleanup, FIFO vs LIFO order, swallowed
explicit panic), so rejection is not vacuous.

Checker run per program (differential/r4_checker.py,
seeded, rerunnable; verdicts/outcomes by Coq vm_compute
over the proved checker/lowering, Python generates terms
only; mutant constructors are harness scaffolding in the
generated Coq file): seed 20261227 full run 1000 expr +
500 stmt programs, lowerings accepted 1000/1000 and
500/500, model mutants rejected 1932/1932, source vs
lowered-target observable outcomes equal 1000/1000 and
500/500, elision verdicts exact 200/200; seed 777 quarter
scale 250/125 accepted, 486/486 mutants rejected,
50/50 elision. Evidence: evidence/rocq-r4/.

Real-IR connection level (honest): shape correspondence
only. Same harness emits subset Nox source, obtains real
frontend IR via `nxc-self ir`, and textually shape-checks
per site: +,-,* sites are llvm.s{add,sub,mul}.with.
overflow.i32 calls, /,% sites are sdiv/srem, panic
branches = add+sub+mul+2*(div+rem), distinct panic
targets are exactly the nix.panic blocks (panic blocks
are shared across sites). 200 programs, 1203 trapping
sites (add 248, sub 256, mul 219, div 242, rem 238),
shape ok 200/200; mutants injected into real IR text
(wrapping add replacing the overflow intrinsic, dropped
panic branch, swallowed nix.panic call) rejected
544/544; negative control caught. The shape checker is
unproved Python and the mutants are textual (not
assembled); no proof connects frontend code
(bootstrap/*.nx) to the model IR, and nothing is proved
about LLVM IR semantics. Frontend-code simulation is
therefore deferred with this exact gap: a proved
refinement from frontend lowering code (or a proved
parser/checker over real IR text) to the model IR.
N14 stays partial: translation validation is now
checker-proved for the model subset and shape-checked
against real IR, but the proved checker is not yet run
per program on actual frontend output in the shipped
pipeline, and coverage is the R1+R2 subset only.

## R5 backend/runtime trusted boundary (28 Dec 2026)

theories/Concurrency.v 312 lines, 19 theorems + 3 examples;
totals 86 theorems + 29 lemmas + 59 examples, 3926 lines,
no Admitted/Axiom, 37 headline Print Assumptions closed
(Coq 8.18.0 local). Abstract scheduler state model
(Ready/Running/Blocked(wake_pending)/Done/Cancelled,
spawn/join/cancel/signal/block/schedule/yield/finish):
signal_wakes_blocked, signal_before_block_not_lost and
block_only_without_pending (no lost wakeup, given atomic
check-and-block), cancel_idempotent/cancel_done_noop/
cancel_makes_terminal, terminal_absorbing under all
transitions, spawn_ready, join_only_terminal/
join_none_if_not_terminal, progress_ready_schedulable
(existence of a scheduling step; fairness NOT proved,
labelled partial -- it is the real scheduler's trusted
obligation), pool_step_length/pool_step_ids. Send/Sync
connection: spawn_payload_ok = sendb, share_ok = syncb,
connected to derivations via R2 soundness; Cell is
Send-not-Sync, Mutex shareable, Rc neither (examples).
False-unsafe counterexample proved:
false_sync_admits_lost_update -- sharing a Cell-like
counter admits read/read/write/write ending at 1 vs
sequential 2; share_ok (MCell _) = false, so a false
`unsafe impl Sync` re-admits exactly that trace. This is
a state-discipline model only: work stealing, timers, IO
reactor and OS threads in std/async.nx (949 LOC) remain
trusted (TRUSTED_BASE.md).

TRUSTED_BASE.md rewritten as complete enumeration from the
actual tree: frontend bootstrap/*.nx 32 files/18298 LOC,
C seed src 29 files/4591 LOC, bridge/host seam
995+950+510+1225 LOC, LLVM 19.1.1 (17.0.6 verified,
pinned selection), GNU ld 2.42, nx Python driver,
allocator/arena, scheduler, glibc, libm (Phase 2 ULP
evidence referenced, not redone), OpenSSL 3, SQLite/zlib/
bzip2/XZ/Brotli/Zstd, Argon2 dlopen contract, Coq kernel
8.18.0 + vm_compute, Python harnesses, SEMANTICS-to-model
correspondence, frontend-to-model-IR refinement gap.
Each row: trusted-for, measured size, evidence, failure
mode, mitigation/replacement path. No CompCert claim.

Unsafe/FFI inventory (N24), measured over shipped .nx,
comments stripped, evidence/rocq-r5/inventory.json:
unsafe blocks 696 (std 682/56 files, bootstrap 14),
unsafe impl Send/Sync 35 (all std, enumerated),
extern declarations 552 (std 538, bootstrap 14; 339 nx2_*
bridge symbols). Obligation classes stated per class in
TRUSTED_BASE.md. Per-API audit of all sites NOT done:
N24 stays partial; N25 remains verified (Phase 0).
Criteria totals unchanged (39/27/2/1/2): R5 bounds the
trusted base, it does not move an evidence class.

Runtime seam differential (new, labelled,
evidence/rocq-r5/seam/): overflow panic prints 1 then
panic exit 101 with location, 2 never printed;
2,000,001-element vector builds/reads ok exit 0;
same program under 16 MiB and 12 MiB vsize caps:
panic: allocation failure at std/vector.nx push, exit
101, no segfault. 3/3 seam checks as expected. Hello/
alloc binary links only libc.so.6 + ld-linux (ldd).

## R6 assurance gate (done, checked)

ASSURANCE.md is the final R1-R6 report. Machine-generated
INVENTORY.md/inventory.json (tools/inventory.py): 86
theorems + 29 lemmas + 59 examples = 174 declarations,
174/174 Print Assumptions closed, Admitted/Axiom scan 0
(injected-Admitted/Axiom negative control caught; scan
strengthened for inline `Proof. Admitted.`).
TRACEABILITY.md (tools/traceability.py): 67 clauses,
PROVED-SUBSET 7, PARTIAL 22, TEST-ONLY 25, TRUSTED 10,
OPEN 3. vm_crosscheck.py: 321 samples, vm/lazy/native
agree 321/321. Two-path clean-copy assurance.sh runs
ALL PASS with byte-identical generated files; absent coqc
exits 3. PROVISIONING.md pins Coq 8.18.0 packages+hashes.
Criteria unchanged (39/27/2/1/2); no verified-compiler
claim. Beyond R6, priority order: frontend-to-model-IR
refinement / proved checker in shipped pipeline (N14),
per-API unsafe audit 696 sites (N24), generics/classes/
floats/captures depth, fairness + real concurrency
semantics, extraction, campaign scale gates.

## F1 frontend-to-model-IR refinement (28 Dec 2026)

theories/RealIR.v 3493 lines: 11 theorems + 80 lemmas +
8 examples; Core.v +1 theorem (rem_intmin_neg1). Totals:
98 theorems + 109 lemmas + 67 examples = 274 declarations,
7435 theory lines, no Admitted/Axiom, headline Print
Assumptions closed (inventory regenerates the full count).

Real-IR fragment model (rinstr/rexec): straight-line
register IR modelling the shapes the real frontend was
inspected to emit (nxc-self ir): llvm.s{add,sub,mul}.with.
overflow.i32 + extractvalue 0/1 + br to nix.panic block;
div/rem guards (icmp eq divisor 0, dividend INT_MIN,
divisor -1, and, panic branches, sdiv/srem) elided iff
divisor literal outside {0,-1}; fixed array int[N] header
(zeroinitializer + gep/store per element), variable index
load/sext/icmp uge/br panic/gep/load, literal in-range
index eliding the check, literal out-of-range keeping it;
print sext+printf / printf literal; top-level defer
print(lit) LIFO at exit; explicit panic call; neg as
ssub 0,a; var use as slot load; let/assign as store.
emit_prog is the model emission for fragment_ok programs
(one fixed array xs, top-level SLet/SAssign/SPrint/
SDefer/SPanic, ELit/EVar/EAdd/ESub/EMul/EDiv/ERem/ENeg/
EIndex over xs). check_real accepts exactly the emitted
sequence (fragment_ok + sequence equality).

Headline check_real_sound: check_real xs p instrs = true
and prog_fuel p <= fuel imply r_obs (rexec rinit instrs)
= s_obs (exec fuel empty [SBlock p]) — accepted real-IR
fragment sequence has identical observable outcome
(status, panic reason, print trace incl LIFO defer prints
on normal exit, none on panic) to the R1 core model.
check_real_emit: model emission always accepted.
check_real_no_mutants / check_real_rejects_mutant:
wrapping add/sub/mul, swallowed panic (flow and branch)
never in an accepted sequence. div_guard_elision /
rem_guard_elision / div_elision_no_guard_panic,
index_elision_emit / index_check_kept_out_of_range:
elision exactly where the frontend elides, check kept
elsewhere. Mutant examples show wrapping, swallowed
panic, dropped bounds check and FIFO cleanup change
observable semantics, so rejection is not vacuous.

Model bug found and fixed in F1: checked_rem INT_MIN (-1)
was Done 0 in the R1 model; SEMANTICS S3.3 says
INT_MIN % -1 traps and the compiled program panics
division overflow (exit 101). Core.v checked_rem now
mirrors checked_div (PDivOverflow when quot out of i32),
rem_correct restated, rem_intmin_neg1 proved; all
theories rechecked.

Per-program run on actual frontend output
(differential/f1_refine.py, seeded 20261228; Python
translator real IR text -> rinstr is TRUSTED, minimized,
round-trip controlled; verdicts/outcomes by Coq
vm_compute over proved check_real): 500 programs full
Coq run — genuine accepted 500/500, observable outcomes
equal 500/500, textual mutants rejected 1000/1000
(wrapping, dropped panic branch, swallowed panic,
dropped bounds, dropped guard, dropped cleanup,
reordered cleanup; ~143 per class), round-trip
500/500, translator errors 0, negative control caught,
32956 rinstr. Translator-only 2000 programs: 0 errors,
round-trip 2000/2000, 132664 rinstr, mutants applicable
1295-1997 per class. Coverage (500): EIndex 1389,
SDefer 732, SPanic 52, array 342. Timing contention-
labelled (load ~5): frontend IR 10.2s/500, translator
1.2s, Coq batch 320.9s; single-program prototype
tools/check_ir.py measured frontend ~18ms, translate
~3ms, Coq ~0.7s (child run). Evidence evidence/rocq-f1/.

Boundaries, honest: straight-line int fragment only —
no if/while CFG, functions/calls, closures, strings,
vectors, generics/classes, floats, bool print, nested
defer scopes. Frontend strength-reduces identity
literals (a+0, 0*a, 1*a emit plain wrapping op) and
promotes literal-only binops to i64: genuine IR for
those is REJECTED by check_real (sound, incomplete;
generator avoids and counts identity_lit_avoided).
Translator, LLVM IR text semantics beyond the modelled
fragment, LLVM itself, C seed/bridge remain trusted
(TRUSTED_BASE.md). No proof that frontend code emits
emit_prog in general; connection is per-program
recognizer acceptance over generated programs.
N14 stays partial: proved checker now runs per program
on actual frontend output for the fragment via opt-in
prototype (tools/check_ir.py), but not in the shipped
pipeline by default, translator trusted, fragment only.
Criteria totals unchanged 39/27/2/1/2.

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

## Item 29 addendum (29 Dec 2026, closure)

New theory Closure29.v (30 declarations: 25 theorems +
5 examples; inventory total 983/983 closed, 0 forbidden):
checkpoint contract (cp29_accept_iff, owner/migration/
zero/empty rejection, cp29_safe_jump_skips_no_cleanup,
may_jump propagation), module-private visibility S6.25
(private_cross_module, resolves_iff, mangle_injective,
plain_ne_mangled), S0.7 emitted shape (no_sites_no_runtime,
branches_eq_sites). Traceability 69 clauses: 7 proved-
subset / 39 partial / 14 test-only / 9 trusted / 0 open.
S6.17/S8.1 are scoped test-only claims; public-CA/live
ACME and native Windows/macOS execution remain owed.
Evidence: evidence/item29-closure-formal.md. Not a
verified compiler.
