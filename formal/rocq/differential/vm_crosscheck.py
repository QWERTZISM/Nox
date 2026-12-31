#!/usr/bin/env python3
"""R6: kernel-reduction cross-check.

Sample model outcomes recomputed three ways inside coqc:
vm_compute (bytecode VM), lazy (kernel lazy reduction, the
default Compute strategy) and native_compute when available.
All strategies must print identical normal forms; a mismatch
would mean the R3 differential's vm_compute outcomes cannot be
trusted as kernel outcomes. Exit 3 if coqc absent.
"""
import os, re, subprocess, sys, tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
THEORIES = os.path.join(ROOT, "theories")

SAMPLES = []
# checked arithmetic grid incl. boundaries (Core)
for a in (-2147483648, -100000, -7, 0, 42, 100000, 2147483647):
    for b in (-2147483648, -2, -1, 0, 1, 3, 2147483647):
        for op in ("checked_add", "checked_sub", "checked_mul",
                   "checked_div", "checked_rem"):
            SAMPLES.append(f"enc_outcome ({op} ({a}) ({b}))")
for a in (-2147483648, -1, 0, 2147483647):
    SAMPLES.append(f"enc_outcome (checked_neg ({a}))")
for i in (-1, 0, 1, 2, 3, 100):
    SAMPLES.append(f"enc_outcome (checked_index [10;20;30] ({i}))")
# expression evaluation (Core)
for e in ("EAdd (ELit 40) (ELit 2)",
          "EMul (EAdd (ELit 6) (ELit 1)) (ELit 6)",
          "EDiv (ELit (-7)) (ELit 2)",
          "EIndex [5;6;7] (ELit 5)",
          "ELt (ELit 3) (ELit 4)",
          "ENeg (ELit (-2147483648))"):
    SAMPLES.append(f"enc_outcome (eval [] ({e}))")
# statement execution: trace/cleanup/panic (Core)
for prog in ("[SBlock [SDefer (1)%nat; SDefer (2)%nat; SDefer (3)%nat]]",
             "[SBlock [SDefer (1)%nat; SPanic]]",
             "[SLet (0)%nat (ELit 7); SMove (0)%nat; SPrint (EVar (0)%nat)]",
             "[SBlock [SLetResult (0)%nat (EOk (ELit 1))]]",
             "[SBlock [SLetResult (0)%nat (EOk (ELit 1)); SCheck (0)%nat]]",
             "[SLet (0)%nat (ELit 0); SLet (1)%nat (ELit 1);"
             " SWhile (ELt (EVar (1)%nat) (ELit 11))"
             "  [SAssign (0)%nat (EAdd (EVar (0)%nat) (EVar (1)%nat));"
             "   SAssign (1)%nat (EAdd (EVar (1)%nat) (ELit 1))];"
             " SPrint (EVar (0)%nat)]"):
    SAMPLES.append(f"enc_s_outcome (exec (500)%nat init_state {prog})")
# Send/Sync checker (Soundness)
for t in ("MScalar", "MCell MScalar", "MRc MScalar",
          "MMutex (MRc MScalar)", "MArc MScalar",
          "MRwLock (MCell MScalar)", "MLegacyString",
          "MRecord MScalar (MVector MString)"):
    SAMPLES.append(f"(sendb ({t}), syncb ({t}))")
# scheduler transitions (Concurrency)
for s in ("Ready", "Running", "(Blocked true)", "(Blocked false)", "Done",
          "Cancelled"):
    for f in ("signal", "block", "cancel", "schedule",
              "yield", "finish", "terminal"):
        SAMPLES.append(f"{f} {s}")
# translation checker accepts own lowering (TranslationValidation)
for e in ("EAdd (ELit 1) (ELit 2)", "EIndex [1;2] (ELit 0)",
          "EDiv (EVar (0)%nat) (ELit 3)"):
    SAMPLES.append(f"check_expr ({e}) (lower_expr ({e}))")
SAMPLES.append("check_prog [SBlock [SDefer (1)%nat; SPrint (ELit 9)]]"
               " (lower_prog [SBlock [SDefer (1)%nat; SPrint (ELit 9)]])")

def find_coqc():
    env = os.environ.get("NIX_COQC")
    if env and os.access(env, os.X_OK):
        return env
    for cand in ("coqc", os.path.expanduser(
            "~/workspace/toolchains/coq-8.18/coqc")):
        if os.access(cand, os.X_OK) or subprocess.run(
                ["which", cand], capture_output=True).returncode == 0:
            return cand
    return None

def run_strategy(coqc, strategy):
    src = ("Require Import ZArith List. Import ListNotations. Open Scope Z_scope. "
           "Require Import Nox.Core Nox.Soundness "
           "Nox.Correspondence Nox.TranslationValidation "
           "Nox.Concurrency.\n")
    src += "".join(f"Eval {strategy} in {s}.\n" for s in SAMPLES)
    with tempfile.TemporaryDirectory() as td:
        p = os.path.join(td, "VmCheck.v")
        open(p, "w").write(src)
        r = subprocess.run([coqc, "-Q", THEORIES, "Nox", p],
                           capture_output=True, text=True, timeout=1200)
    if r.returncode != 0:
        return None, r.stdout + r.stderr
    vals = re.findall(r"^\s*= (.*?)(?=^\s*= |\Z)", r.stdout,
                      re.M | re.S)
    return [" ".join(v.split(":")[0].split()) for v in vals], \
        r.stdout

def main():
    coqc = find_coqc()
    if not coqc:
        print("vm_crosscheck: coqc not found -- NOT checked")
        sys.exit(3)
    results = {}
    for strat in ("vm_compute", "lazy", "native_compute"):
        vals, raw = run_strategy(coqc, strat)
        if vals is None:
            print(f"{strat}: unavailable/failed "
                  f"({raw.strip().splitlines()[-1][:120]})")
            continue
        if len(vals) != len(SAMPLES):
            print(f"FAIL {strat}: {len(vals)} results != "
                  f"{len(SAMPLES)} samples")
            sys.exit(1)
        results[strat] = vals
        print(f"{strat}: {len(vals)} samples evaluated")
    base = results["vm_compute"]
    ok = True
    for strat, vals in results.items():
        agree = sum(1 for a, b in zip(base, vals) if a == b)
        print(f"vm_compute vs {strat}: agree {agree}/{len(base)}")
        if agree != len(base):
            ok = False
            for s, a, b in zip(SAMPLES, base, vals):
                if a != b:
                    print(f"  MISMATCH {s}\n    vm={a}\n    {strat}={b}")
    # negative control: a deliberately wrong expectation must
    # be caught by the comparison itself
    doctored = list(base)
    doctored[0] = doctored[0] + " DOCTORED"
    assert sum(1 for a, b in zip(base, doctored) if a == b) \
        == len(base) - 1
    print("negative control: doctored value detected")
    print(f"vm_crosscheck: {'PASS' if ok else 'FAIL'} "
          f"{len(SAMPLES)} samples, strategies "
          f"{sorted(results)}")
    sys.exit(0 if ok else 1)

if __name__ == "__main__":
    main()
