# Clause-to-test map (N02, Phase 2)

Every SEMANTICS.md normative clause maps to an executable test
or an explicit OPEN obligation. `phase2` = tests/phase2_conformance.py.
Kinds: pos/neg/boundary/model. OPEN rows are not evidence; they
are tracked obligations with their phase. S9 seed divergences are
enumerated in SEMANTICS.md and differentially tested by
tests/fuzz_compiler.py diff mode + semantics.py seed column.

| Clause | Obligation | Evidence | Kind |
|---|---|---|---|
| S0.1 | panic format/exit 101/no unwinding | phase2 S0.1; semantics.py; panic suite | pos+neg |
| S0.2 | complete panic operation list; FP never panics | phase2 traps; checked_arithmetic.py | boundary |
| S0.3 | compile-time rejects located | phase2 rejects; semantics.py | neg |
| S0.4 | panic/assert/unreachable terminal, lazy msg | phase2 S0.4 | pos+neg |
| S0.5 | panic hook signature/weak default | semantics.py (hook cases) | pos |
| S0.6 | fiber panic kills process 101 | concurrency.py; async.py | pos |
| S0.7 | non-panic path no added checks; no runtime if no site | item29_ir_inspection.py (both drivers, sampled) | pos+neg |
| S1.1 | type widths, signed char, bool, float/double | phase2 sizeof; abi.py | boundary |
| S1.2 | literal adaptation, hex/binary, suffix rejects | phase2 N03 | pos+neg |
| S1.3 | literal out of range reject, INT_MIN expressible | phase2 S1.3 | boundary |
| S1.4 | enum 4-byte, numbering, ==/switch only | phase2 enum; semantics.py | pos+neg |
| S2.1 | no implicit conversions | phase2 S2.1 | neg |
| S2.2 | identical operand types | phase2 S2.2 | neg |
| S2.3 | explicit cast, widening preserves | phase2 literal-vs-cast | pos |
| S2.4 | checked integer conversions trap | phase2 S2.4; checked_arithmetic.py | boundary |
| S2.5 | float<->int conversion rules | phase2 N06 traps | boundary |
| S2.6 | bool conversions, NaN true | phase2 N06 | boundary |
| S2.7 | enum->int only | phase2 S2.7 | pos+neg |
| S2.8 | string/record/callback casts rejected | semantics.py | neg |
| S3.1 | checked + - * incl unsigned, no promotion | phase2 S3.1; checked_arithmetic.py | boundary |
| S3.2 | unary minus signed only, INT_MIN traps | semantics.py; checked_arithmetic.py | boundary |
| S3.3 | div/mod truncation signs, zero/INT_MIN traps | phase2 S3.3 | boundary |
| S3.4 | exact comparisons, mixed rejected | phase2 S2.2 family | neg |
| S3.5 | shift count rule, << bit-pattern wrap | phase2 S3.5 | boundary |
| S3.6 | bitwise width, C-like precedence, no +=/?: | phase2 N03 | pos+neg |
| S3.7 | wrapping_* intrinsics, div-zero still traps | phase2 S3.7 | boundary |
| S4.1 | IEEE FP, inf/NaN, signed zero, no % | phase2 N06 bit matrix | boundary |
| S4.2 | %g float printing | phase2 N06 prints; semantics.py | pos |
| S5.1 | pointers unsafe-only, exposure, no return local | phase2 S5.1; ownership.py | neg |
| S5.2 | no null, no pointer comparison/cast | semantics.py | neg |
| S5.3 | ptr_offset deref bounds guard, ptr_diff | semantics.py; cinterop.py | boundary |
| S5.4 | volatile/MMIO/asm whitelist | kernel.py; semantics.py | pos+neg |
| S5.5 | inline asm constraints/templates validated | semantics.py (asm cases) | neg |
| S5.6 | ptr/int casts, goto/label, select_type | cinterop.py; semantics.py | pos+neg |
| S6.1 | layout natural/packed, sizeof/alignof/offsetof | phase2 S6.1; abi.py | boundary |
| S6.2 | initialized at declaration, alloc bounds | semantics.py | neg |
| S6.3 | index bounds-checked incl negative | phase2 S6.3; bounds_elim.py | boundary |
| S6.4 | string concat/substr/len/content equality | semantics.py; strings tests | boundary |
| S6.5 | deterministic lexical cleanup, defer LIFO | phase2 defer; formal cleanup_order.smt2 | pos |
| S6.6 | left-to-right evaluation order | phase2 generated side effects; semantics.py | pos |
| S6.7 | move-only collection elements | ownership.py; formal_ownership.py | pos+neg |
| S6.8 | allocator failure handling | alloc_race.py | neg |
| S6.9 | owned String semantics | strings tests; phase1 generics owning | pos |
| S6.10 | closures capture/move rules | closures.py | pos+neg |
| S6.11 | async fibers, preemption progress | async.py; concurrency.py; phase1 N26 | pos |
| S6.12 | Send/Sync proof obligations | send_sync.py; formal send_sync.smt2 | pos+neg |
| S6.13 | list/dict literals and indexing | literals.py | pos+neg |
| S6.14 | context/structured concurrency | context_concurrency.py | pos |
| S6.15 | database/sql library contract | database_sql.py | pos |
| S6.16 | encoding library contract | encoding.py | pos+neg |
| S6.17 | TLS+ACME library contract | item29_tls_acme.py (OpenSSL differential + fake ACME, local only); tls.py | pos+neg |
| S6.18 | observability library contract | profile/observability tests (profile flake Phase 1) | pos |
| S6.19 | testing library contract | tooling.py | pos |
| S6.20 | formal ownership model scope | formal_ownership.py; ownership.smt2 | model |
| S6.21 | formal compiler tranche scope | formal_compiler.py; translation_validate.py | model |
| S6.22 | group borrowing/churn | valen_group.py; group_borrow.smt2 | pos+neg |
| S6.23 | borrowed views/TempArena validity | views_arena.py 29/29 + phase3_profiles N23 matrix (shrink/reset/rewind/mutation/owned conversion) | pos+neg |
| S6.24 | must-use Result | phase2 S6.24; must_use_result.py; must_use_result.smt2 | neg |
| S6.25 | module-private visibility (plain modules) | item29_module_private.py | pos+neg |
| S7.1 | extern C function, unsafe call | cinterop.py; abi.py | pos+neg |
| S7.1a | FFI-safe types at boundary | abi.py (537 checks) | boundary |
| S7.1b | library-mode exports mini_<name> | cinterop.py; abi.py | pos |
| S7.1c | identical extern redeclaration deduplicated; conflict/extern-vs-def rejected | item28e_tools_targets.py; item28f_formal.py dedup | pos+neg |
| S7.2 | atomics operations/orderings | concurrency.py; semantics.py | pos |
| S7.3 | threads parallel_run | concurrency.py | pos |
| S7.4 | thread shutdown/race checking | alloc_race.py; phase1 TSan controls; item28f_formal.py tsan | pos+neg |
| S7.5 | remaining-C interop; checkpoint contract (owner containment + checker gate) | cinterop.py; item28f_formal.py checkpoint; item29_checkpoint.py | boundary |
| S8.1 | per-target verified matrix (scoped; native win/mac owed) | abi.py; cross.py; item29_targets_matrix.py | boundary |
| S8.2 | resource limits located diagnostics | phase2 N19; guard_budgets.py | boundary |

Total: 69 clauses, 0 OPEN. S6.17/S8.1 are scoped claims:
public-CA/live ACME and native Windows/macOS execution
remain external evidence owed, labelled in SEMANTICS.md
and skip-labelled in the item29 suites, never passes.
