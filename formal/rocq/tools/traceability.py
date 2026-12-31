#!/usr/bin/env python3
"""R6: clause -> proof -> test traceability.

Parses ../CLAUSE_MAP.md (69 SEMANTICS clauses + test evidence),
attaches the Rocq theorem(s) covering each clause in the
modelled subset, and writes TRACEABILITY.md. Labels:
  PROVED-SUBSET  theorem covers the modelled fragment of the
                 clause; remainder (named) is test/trusted
  PARTIAL        theorem coverage is adjacent/incomplete
  TEST-ONLY      no theorem; executable test evidence only
  TRUSTED        unsafe/FFI/host boundary, not proved
  OPEN           obligation open in CLAUSE_MAP itself
Fails if a clause is unmapped or a named theorem does not
exist in inventory.json (run tools/inventory.py first).
"""
import json, os, re, sys
from collections import Counter

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

# clause: (label, [theorems], remainder note)
MAP = {
 "S0.1": ("PARTIAL", ["block_panic_no_cleanup", "panic_no_cleanup",
          "exec_sound"], "panic format/exit 101 test-only"),
 "S0.2": ("PARTIAL", ["checked_add_correct", "checked_div_zero",
          "checked_index_out_of_range", "fadd_never_panics",
          "fmul_never_panics"],
          "FP-never-panics modelled (Expansion28 shape); full op list test-only"),
 "S0.3": ("PARTIAL", ["use_after_move_not_typed",
          "must_use_one_of_two_unchecked_not_typed"],
          "located frontend diagnostics test-only; R3 rejection correspondence"),
 "S0.4": ("TEST-ONLY", [], "panic/assert/unreachable terminal"),
 "S0.5": ("TEST-ONLY", [], "panic hook"),
 "S0.6": ("TEST-ONLY", [], "fiber panic kills process; R5 scheduler model adjacent, not this clause"),
 "S0.7": ("PARTIAL", ["bounds_elision_safe",
          "elided_index_correct_under_precondition",
          "div_guard_elision", "index_elision_emit",
          "no_sites_no_runtime", "branches_eq_sites",
          "wrapping_float_no_sites"],
          "elision proved + emitted-shape model (Closure29) + sampled IR inspection both drivers item29_ir_inspection.py; sampled, not all programs; seed panic blocks weighted but not relocated, seed proven-index elision weaker (labelled in suite)"),
 "S1.1": ("PARTIAL", ["align_up_multiple", "packed_offsets_length",
          "sum_sizes_nonneg"],
          "layout arithmetic modelled; real widths/ABI test-only"),
 "S1.2": ("PARTIAL", ["hex_literal_value", "binary_literal_value",
          "literal_range_check"],
          "digit values/range modelled; full literal grammar test-only"),
 "S1.3": ("PARTIAL", ["div_intmin_neg1", "checked_neg_correct"],
          "INT_MIN literal expressible is frontend test"),
 "S1.4": ("PARTIAL", ["enum_ok_range", "enum_disc_to_int"],
          "discriminant range modelled; switch/== frontend test"),
 "S2.1": ("PARTIAL", ["eval_typed", "exec_no_type_error"],
          "no implicit conversions in typed core; frontend rejection test"),
 "S2.2": ("PARTIAL", ["eval_typed", "exec_no_type_error"],
          "identical operand types in typed core; frontend test"),
 "S2.3": ("PARTIAL", ["cast_widening_preserves",
          "cast_in_range_exact"],
          "widening/in-range casts modelled; full cast matrix test"),
 "S2.4": ("PARTIAL", ["checked_bin_correct"],
          "checked i32 arithmetic; other-width conversions test"),
 "S2.5": ("PARTIAL", ["float_to_int_nan_traps",
          "float_to_int_in_range", "int_to_float_roundtrip"],
          "conversion shape modelled; rounding test-only"),
 "S2.6": ("PARTIAL", ["float_to_bool_nan_true",
          "float_to_bool_zero_false"],
          "NaN/zero truthiness modelled; other conversions test"),
 "S2.7": ("PARTIAL", ["enum_disc_to_int"],
          "discriminant value modelled; rejection direction test"),
 "S2.8": ("TEST-ONLY", [], "rejected casts"),
 "S3.1": ("PROVED-SUBSET", ["checked_add_correct",
          "checked_sub_correct", "checked_mul_correct",
          "check_real_sound"],
          "i32 signed proved incl F1 real-IR overflow-intrinsic fragment; unsigned/other widths test-only"),
 "S3.2": ("PROVED-SUBSET", ["checked_neg_correct",
          "neg_intmin_traps"], "i32 signed proved"),
 "S3.3": ("PROVED-SUBSET", ["checked_div_correct", "rem_correct",
          "quot_rem_identity", "div_intmin_neg1",
          "rem_intmin_neg1", "checked_div_zero",
          "div_guard_elision"],
          "i32 truncating div/rem proved incl INT_MIN%-1 trap (model bug fixed F1) + guard elision"),
 "S3.4": ("PARTIAL", ["eval_typed"],
          "ELt/EEq in typed core; mixed-type rejection frontend test"),
 "S3.5": ("PARTIAL", ["shl_count_out_of_range",
          "shr_count_out_of_range", "shl_wraps_pattern",
          "shr_arithmetic_negative"],
          "i32 shift count/wrap modelled + differential; other widths test"),
 "S3.6": ("PARTIAL", ["band_comm", "mask32_range",
          "gparse_precedence", "gprec_mul_gt_add",
          "gparse_rejects_trailing_op"],
          "bitwise + precedence grammar fragment modelled, 60-expr differential; full grammar test"),
 "S3.7": ("PARTIAL", ["check_wrapping_add_rejected",
          "check_wrapping_sub_rejected",
          "check_wrapping_mul_rejected"],
          "checker rejects wrapping lowering; wrapping_* intrinsics themselves test-only"),
 "S4.1": ("PARTIAL", ["fadd_never_panics", "feq_nan_refl_false",
          "fadd_inf_neg_inf_nan", "signed_zero_recip_differs"],
          "IEEE shape (NaN/inf/signed zero) modelled; rounding/ULP test-only"),
 "S4.2": ("TEST-ONLY", [], "float printing"),
 "S5.1": ("TRUSTED", ["use_after_move_not_typed"],
          "raw pointers unsafe-only; safe-side ownership proved, pointer use trusted"),
 "S5.2": ("PARTIAL", ["eval2_typed"],
          "extended fragment has no null value and is type-sound; pointer rules test"),
 "S5.3": ("TRUSTED", [], "ptr_offset/ptr_diff unsafe boundary"),
 "S5.4": ("TRUSTED", [], "volatile/MMIO/asm whitelist"),
 "S5.5": ("TRUSTED", [], "inline asm"),
 "S5.6": ("TRUSTED", [], "ptr/int casts, goto, select_type"),
 "S6.1": ("PARTIAL", ["align_up_multiple", "align_up_ge",
          "packed_offsets_example"],
          "align/offset arithmetic modelled; sizeof/alignof ABI test"),
 "S6.2": ("PARTIAL", ["exec_sound"],
          "store typing preservation; declaration/alloc rules frontend+runtime test"),
 "S6.3": ("PROVED-SUBSET", ["checked_index_in_range",
          "checked_index_out_of_range", "bounds_elision_safe",
          "elided_index_correct_under_precondition",
          "elided_index_counterexample_outside",
          "index_elision_emit", "index_check_kept_out_of_range"],
          "model index + elision proved incl F1 emitted fixed-array fragment; all collection types test"),
 "S6.4": ("PARTIAL", ["string_concat_len", "string_concat_assoc",
          "substr2_length_le", "substr2_past_end"],
          "concat/substr bounds modelled; Unicode test-only"),
 "S6.5": ("PROVED-SUBSET", ["defers_exactly_once",
          "block_exit_cleanup", "cleanup_count_occ",
          "nested_cleanup_order", "block_panic_no_cleanup"],
          "defer/drop cleanup in model; resource types beyond model test"),
 "S6.6": ("PARTIAL", ["eval_deterministic"],
          "determinism proved; left-to-right order test"),
 "S6.7": ("PARTIAL", ["use_after_move_not_typed",
          "double_move_not_typed", "use_after_drop_not_typed"],
          "move/drop static rejection; move-only collection elements deferred"),
 "S6.8": ("TRUSTED", [], "allocator failure; R5 seam differential 3/3"),
 "S6.9": ("PARTIAL", ["string_concat_len", "legacy_string_neither"],
          "owned String byte-list model; full String API test"),
 "S6.10": ("PARTIAL", ["closure_capture_42", "closure_typed",
           "eval_f_typed", "closure_capture_apply",
           "once_apply_at_most_once", "eval2_typed"],
           "copy captures + FnOnce state model; borrow/move captures test"),
 "S6.11": ("PARTIAL", ["progress_ready_schedulable",
           "signal_before_block_not_lost", "pending_wakeup_never_blocks"],
           "abstract scheduler; fairness labelled partial/trusted, real fibers test"),
 "S6.12": ("PROVED-SUBSET", ["derives_send_sound",
           "derives_sync_sound", "send_sync_complete",
           "spawn_payload_derivation", "share_derivation"],
           "modelled types proved both directions; unsafe impl excluded/trusted"),
 "S6.13": ("PARTIAL", ["vec_push_index_len", "vec_index_oob_panics",
           "vec_map_int_length", "vec_fold_sum_app", "eval2_typed"],
           "vector ops modelled; dicts/literals test-only"),
 "S6.14": ("PARTIAL", ["join_only_terminal", "cancel_idempotent",
           "terminal_absorbing"],
           "join/cancel state discipline; context API test"),
 "S6.15": ("TEST-ONLY", [], "database/sql library contract"),
 "S6.16": ("TEST-ONLY", [], "encoding library contract"),
 "S6.17": ("TEST-ONLY", [],
           "local OpenSSL s_server/s_client differential + labelled fake ACME item29_tls_acme.py, tls.py matrix; public CA / live external ACME owed (owner/external), not claimed"),
 "S6.18": ("TEST-ONLY", [], "observability library contract"),
 "S6.19": ("TEST-ONLY", [], "testing library contract"),
 "S6.20": ("PARTIAL", ["exec_sound", "eval_o_typed"],
           "ownership model scope: this development is the model"),
 "S6.21": ("PARTIAL", ["check_prog_sound", "lower_prog_correct",
           "check_prog_lower", "proved_ir_parser_pipeline",
           "proved_ir_parser_rejects_mutant"],
           "canonical IR text parse+check proved, no trusted translator in that path; frontend emitting canonical form differential"),
 "S6.22": ("PARTIAL", ["borrow_readable",
           "borrow_after_move_rejected"],
           "single borrow model; group borrowing/churn test"),
 "S6.23": ("TEST-ONLY", [], "borrowed views/TempArena"),
 "S6.24": ("PROVED-SUBSET", ["must_use_unchecked_panics",
           "must_use_one_of_two_unchecked_not_typed",
           "must_use_two_checked_typed", "must_use_checked_ok"],
           "multiple obligations in typing+machine state; all Result types frontend test"),
 "S6.25": ("PARTIAL", ["private_cross_module",
           "private_same_module", "public_anywhere",
           "resolves_iff", "mangle_injective",
           "plain_ne_mangled"],
           "visibility/mangling model (Closure29) + item29_module_private.py; frontend-only (seed rejects, S9), separate-units excluded, no friend/package visibility (synci_* stays public)"),
 "S7.1": ("TRUSTED", [], "extern C unsafe call boundary"),
 "S7.1a": ("TRUSTED", [], "FFI-safe types at boundary"),
 "S7.1b": ("TRUSTED", [], "library-mode exports"),
 "S7.1c": ("PARTIAL", ["dedup_names_nodup", "dedup_emitted_subset",
           "dedup_idempotent", "dedup_conflicting_signature"],
           "dedup model proved; frontend correspondence differential item28e/item28f"),
 "S7.2": ("TEST-ONLY", [], "atomics/orderings not modelled"),
 "S7.3": ("PARTIAL", ["spawn_payload_derivation",
          "share_derivation", "progress_ready_schedulable"],
          "spawn/share payload discipline; real threads test"),
 "S7.4": ("PARTIAL", ["tsan_switch_no_new_hb",
           "tsan_race_not_masked", "migrate_preserves_fiber"],
           "fiber-switch discipline modelled + race differential; TSan runtime trusted"),
 "S7.5": ("PARTIAL", ["cp_cross_fiber_rejected",
           "cp_migrated_rejected", "cp_same_owner_accepted",
           "chan_forged_same_size_rejected",
           "cp29_accept_iff",
           "cp29_safe_jump_skips_no_cleanup",
           "cp29_cleanup_needs_ack", "may_jump_chain"],
           "checkpoint owner containment + item29 checker gate (direct/may-jump cleanup, literal zero, defer) modelled/differential; indirect-call/method/generic propagation and same-stack lock contract trusted"),
 "S8.1": ("TEST-ONLY", [],
          "scoped verified matrix item29_targets_matrix.py + abi.py/cross.py/platforms.py (x86-64 native, qemu aarch64/armv7/riscv64, Wine, macOS object/link, wasm Node WASI); native Windows/macOS execution owed, skip-labelled"),
 "S8.2": ("TEST-ONLY", [], "resource limits diagnostics"),
}

def main():
    clause_map = open(os.path.join(ROOT, "..", "CLAUSE_MAP.md")).read()
    rows = []
    for line in clause_map.splitlines():
        m = re.match(r"\| (S[\d.]+[a-z]?) \| ([^|]+) \| ([^|]+) \|"
                     r" ([^|]+) \|", line)
        if m:
            rows.append([g.strip() for g in m.groups()])
    inv = json.load(open(os.path.join(ROOT, "inventory.json")))
    known = {d["name"] for d in inv["declarations"]}
    errors = []
    if len(rows) != 69:
        errors.append(f"clauses parsed {len(rows)} != 69")
    for clause, *_ in rows:
        if clause not in MAP:
            errors.append(f"{clause} unmapped")
    for clause, (label, thms, _) in MAP.items():
        for t in thms:
            if t not in known:
                errors.append(f"{clause}: unknown theorem {t}")
    if errors:
        print("\n".join("FAIL " + e for e in errors))
        sys.exit(1)
    counts = Counter(MAP[c][0] for c, *_ in rows)
    md = ["# Clause -> proof -> test traceability (R6)",
          "",
          "Generated by `tools/traceability.py` from",
          "`../CLAUSE_MAP.md` (test evidence) + theorem mapping",
          "validated against `inventory.json`. Labels:",
          "PROVED-SUBSET = theorem covers modelled fragment,",
          "remainder named; PARTIAL = adjacent/incomplete theorem",
          "coverage; TEST-ONLY; TRUSTED = unsafe/FFI/host",
          "boundary; OPEN = obligation open in CLAUSE_MAP.",
          "",
          f"Counts ({len(rows)} clauses): " +
          ", ".join(f"{k} {counts[k]}" for k in
                    ("PROVED-SUBSET", "PARTIAL", "TEST-ONLY",
                     "TRUSTED", "OPEN")),
          "",
          "| Clause | Obligation | Label | Theorem(s) | "
          "Remainder | Test evidence (CLAUSE_MAP) |",
          "|---|---|---|---|---|---|"]
    for clause, oblig, evidence, kind in rows:
        label, thms, note = MAP[clause]
        md.append(f"| {clause} | {oblig} | {label} | " +
                  (", ".join(f"`{t}`" for t in thms) or "-") +
                  f" | {note} | {evidence} |")
    with open(os.path.join(ROOT, "TRACEABILITY.md"), "w") as f:
        f.write("\n".join(md) + "\n")
    print(f"traceability: {len(rows)} clauses, " +
          ", ".join(f"{k} {counts[k]}" for k in sorted(counts)))

if __name__ == "__main__":
    main()
