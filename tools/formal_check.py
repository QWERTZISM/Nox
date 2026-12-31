#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Machine-check the formal models (0.102 ownership, 0.108
core semantics + branch join, formal/).

Runs the SMT-LIB files in formal/ through z3 and verifies the
exact expected verdict sequence: consistency checks must be
"sat", theorem checks (negations) must be "unsat".  Any other
verdict, solver error, or missing/extra check is a failure.

z3 is obtained user-locally, no sudo (formal/README.md):
    pip install --user z3-solver     # provides ~/.local/bin/z3
    # or: pip install --target ~/workspace/z3-local z3-solver
Lookup order: $NIX_Z3, PATH, ~/.local/bin/z3,
~/workspace/z3-local/bin/z3.  Exit 3 when no z3 is found so the
gate suite can record an honest skip instead of a false pass.
"""
import os, shutil, subprocess, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

# Expected verdicts in file order.  Theorem names are listed in
# formal/README.md; keep this manifest in sync when adding checks.
EXPECTED = {
    "formal/arith_elision.smt2": ["sat"] + ["unsat"] * 4,
    "formal/ownership.smt2": ["sat", "sat"] + ["unsat"] * 13,
    "formal/send_sync.smt2": ["sat", "sat"] + ["unsat"] * 20,
    "formal/core_semantics.smt2": ["sat", "sat"] + ["unsat"] * 16,
    "formal/branch_join.smt2": ["sat", "sat"] + ["unsat"] * 12,
    "formal/group_borrow.smt2": ["sat", "sat"] + ["unsat"] * 8,
    "formal/must_use_result.smt2": ["sat", "sat"] + ["unsat"] * 10,
    "formal/bounds_elision.smt2": ["sat", "sat"] + ["unsat"] * 12,
    "formal/cleanup_order.smt2": ["sat", "sat"] + ["unsat"] * 10,
    "formal/multi_binding.smt2": ["sat", "sat"] + ["unsat"] * 10,
}

def find_z3():
    cand = [os.environ.get("NIX_Z3"), shutil.which("z3"),
            str(Path.home() / ".local/bin/z3"),
            str(Path.home() / "workspace/z3-local/bin/z3")]
    for c in cand:
        if c and Path(c).exists() and os.access(c, os.X_OK):
            return c
    return None

def check_file(z3, rel):
    p = ROOT / rel
    r = subprocess.run([z3, str(p)], capture_output=True,
                       text=True, timeout=300)
    got = [ln.strip() for ln in r.stdout.splitlines() if ln.strip()]
    want = EXPECTED[rel]
    if r.returncode != 0 or r.stderr.strip():
        return False, f"{rel}: solver error rc={r.returncode} {r.stderr[:300]}"
    if got != want:
        return False, f"{rel}: verdicts {got} != expected {want}"
    return True, f"{rel}: {len(want)} checks " \
                 f"({want.count('unsat')} theorems unsat, " \
                 f"{want.count('sat')} consistency sat)"

def main():
    z3 = find_z3()
    if not z3:
        print("formal_check: no z3 found (set NIX_Z3 or "
              "pip install --user z3-solver); proof NOT checked")
        return 3
    ver = subprocess.run([z3, "--version"], capture_output=True,
                         text=True).stdout.strip()
    ok = True
    for rel in EXPECTED:
        good, msg = check_file(z3, rel)
        print(("PASS " if good else "FAIL ") + msg)
        ok = ok and good
    print(f"formal_check: z3 {ver} at {z3}")
    return 0 if ok else 1

if __name__ == "__main__":
    sys.exit(main())
