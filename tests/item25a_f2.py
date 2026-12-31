#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Item 25 tranche A (F2) genuine/mutant harness.

Scope: the proved canonical IR-text parser in
formal/rocq/theories/F2.v (parse_ir_text over RealIR rinstr).
This harness independently encodes random well-formed rinstr
programs into the documented canonical byte fragment
(unary opcode, sign-magnitude unary Z fields, newline per
instruction; see F2.v section 5) and asks Coq (vm_compute)
to parse them back: genuine programs must parse to exactly
the generated instruction list.  Mutants must be rejected
(parse = None): mutant-opcode instructions (wrapping /
swallowed-panic forms), negative nat fields, bad rval tags,
bad panic-reason codes, truncated text, and garbage bytes.

It does NOT test real LLVM-ish frontend text: translating
that into the canonical fragment remains trusted/differential
(the F1 translator), as labelled in the evidence file.
Literal magnitudes are kept small because the canonical
encoding is unary; out-of-i32 literal rejection is proved
abstractly in F2.v (parse soundness), not exercised here
with a 2^31-byte unary literal.

Usage: item25a_f2.py [--seed N] [--programs N] [--keep-stage]
Exit 0 iff every genuine program is accepted exactly and
every mutant is rejected; exit 3 if coqc / Nox.F2 is absent
(NOT a pass); exit 1 on expectation failure.
"""
import argparse, os, random, shutil, subprocess, sys, tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]          # work/
COQC_CANDIDATES = [os.environ.get("NIX_COQC", ""),
                   shutil.which("coqc") or "",
                   str(Path.home() /
                       "workspace/toolchains/coq-8.18/coqc")]

REASONS = ["POverflow", "PDivByZero", "PDivOverflow",
           "PIndexOutOfBounds", "PUseAfterMove",
           "PMustUseUnchecked", "PExplicit", "PTypeError"]
OPS = ["OAdd", "OSub", "OMul"]

# opcode assignment, mirroring F2.v f2_opcode_of / f2_arity
OPCODE = {
    "IStore": 0, "ILoad": 1, "IOverflow": 2,
    "IExtractVal": 3, "IExtractFlag": 4, "IBranchPanic": 5,
    "IIcmpEqLit": 6, "IAnd": 7, "ISdiv": 8, "ISrem": 9,
    "ISext": 10, "IIcmpUgeLit": 11, "IArrayZero": 12,
    "IArrayStoreLit": 13, "IArrayLoad": 14, "ISextPrint": 15,
    "IPrintLit": 16, "IPanicCall": 17, "IRet": 18,
    # mutants: parser must reject these opcodes
    "IBranchPanicSwallowed": 19, "IAddWrap": 20,
    "ISubWrap": 21, "IMulWrap": 22, "IPanicSwallowed": 23,
}


def print_nat(n):
    return [49] * n + [48]          # '1'*n + '0'


def print_z(z):
    if z >= 0:
        return [43] + print_nat(z)  # '+' magnitude
    return [45] + print_nat(-z)     # '-' magnitude


def rval_fields(rv):
    kind, val = rv
    return [0, val] if kind == "RReg" else [1, val]


def fields_of(instr):
    """instr: (name, [args]); args are ints, rvals, op/reason
    names.  Returns the Z field list, mirroring F2.v."""
    name, args = instr
    out = []
    for a in args:
        if isinstance(a, tuple):
            out += rval_fields(a)
        elif isinstance(a, str):
            out.append((OPS if a in OPS else REASONS).index(a))
        else:
            out.append(a)
    return out


def encode_instr(instr):
    name, _ = instr
    bs = print_nat(OPCODE[name])
    for z in fields_of(instr):
        bs += print_z(z)
    return bs + [10]                # newline


def encode_program(prog):
    bs = []
    for instr in prog:
        bs += encode_instr(instr)
    return bs


def coq_nat(n):
    return f"{n}%nat"


def coq_z(n):
    return f"({n})%Z"


def coq_rval(rv):
    kind, val = rv
    if kind == "RReg":
        return f"(RReg {coq_nat(val)})"
    return f"(RLit {coq_z(val)})"


# argument kinds per constructor, for Coq term generation
ARG_KINDS = {
    "IStore": ["nat", "rval"], "ILoad": ["nat", "nat"],
    "IOverflow": ["op", "nat", "rval", "rval"],
    "IExtractVal": ["nat", "nat"],
    "IExtractFlag": ["nat", "nat"],
    "IBranchPanic": ["nat", "reason"],
    "IBranchPanicSwallowed": ["nat"],
    "IIcmpEqLit": ["nat", "rval", "z"],
    "IAnd": ["nat", "nat", "nat"],
    "ISdiv": ["nat", "rval", "rval"],
    "ISrem": ["nat", "rval", "rval"],
    "ISext": ["nat", "rval"],
    "IIcmpUgeLit": ["nat", "rval", "z"],
    "IArrayZero": ["nat", "nat"],
    "IArrayStoreLit": ["nat", "nat", "nat", "z"],
    "IArrayLoad": ["nat", "nat", "nat", "rval"],
    "ISextPrint": ["nat", "rval"],
    "IPrintLit": ["z"], "IPanicCall": ["reason"],
    "IRet": [],
    "IAddWrap": ["nat", "rval", "rval"],
    "ISubWrap": ["nat", "rval", "rval"],
    "IMulWrap": ["nat", "rval", "rval"],
    "IPanicSwallowed": [],
}

GENUINE = [n for n in ARG_KINDS if OPCODE[n] < 19]
MUTANT_INSTRS = [n for n in ARG_KINDS if OPCODE[n] >= 19]


def coq_instr(instr):
    name, args = instr
    parts = []
    for kind, a in zip(ARG_KINDS[name], args):
        if kind == "nat":
            parts.append(coq_nat(a))
        elif kind == "z":
            parts.append(coq_z(a))
        elif kind == "rval":
            parts.append(coq_rval(a))
        else:
            parts.append(a)
    return "(" + " ".join([name] + parts) + ")"


def coq_bytes(bs):
    return "[" + "; ".join(coq_nat(b) for b in bs) + "]"


class Gen:
    def __init__(self, rng):
        self.rng = rng

    def nat(self):
        return self.rng.randint(0, 12)

    def z(self):
        return self.rng.randint(-20, 20)

    def rval(self):
        if self.rng.random() < 0.6:
            return ("RReg", self.nat())
        return ("RLit", self.z())

    def instr(self, name=None):
        name = name or self.rng.choice(GENUINE)
        args = []
        for kind in ARG_KINDS[name]:
            if kind == "nat":
                args.append(self.nat())
            elif kind == "z":
                args.append(self.z())
            elif kind == "rval":
                args.append(self.rval())
            elif kind == "op":
                args.append(self.rng.choice(OPS))
            else:
                args.append(self.rng.choice(REASONS))
        return (name, args)

    def program(self):
        return [self.instr()
                for _ in range(self.rng.randint(1, 8))]


def make_mutants(gen, prog):
    """Two mutant byte strings per program, rotating classes.
    Each returns (class, bytes)."""
    rng = gen.rng
    out = []
    classes = ["mutant_opcode", "negative_nat_field",
               "bad_rval_tag", "bad_reason_code",
               "truncated", "garbage_byte"]
    for cls in rng.sample(classes, 2):
        if cls == "mutant_opcode":
            instr = gen.instr(rng.choice(MUTANT_INSTRS))
            out.append((cls, encode_instr(instr)))
        elif cls == "negative_nat_field":
            # ILoad with first field -1: dec_nat must reject
            bs = print_nat(OPCODE["ILoad"]) + print_z(-1) \
                + print_z(3) + [10]
            out.append((cls, bs))
        elif cls == "bad_rval_tag":
            # IStore slot 1, rval tag 7: dec_rval must reject
            bs = print_nat(OPCODE["IStore"]) + print_z(1) \
                + print_z(7) + print_z(5) + [10]
            out.append((cls, bs))
        elif cls == "bad_reason_code":
            # IPanicCall reason code 99: dec_reason rejects
            bs = print_nat(OPCODE["IPanicCall"]) \
                + print_z(99) + [10]
            out.append((cls, bs))
        elif cls == "truncated":
            bs = encode_program(prog)
            out.append((cls, bs[:-1]))   # drop final newline
        else:  # garbage_byte
            bs = encode_program(prog)
            out.append((cls, [200] + bs))
    return out


def find_coqc():
    for c in COQC_CANDIDATES:
        if c and Path(c).exists():
            return c
    return None


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--seed", type=int, default=20261228)
    ap.add_argument("--programs", type=int, default=300)
    ap.add_argument("--keep-stage", action="store_true")
    args = ap.parse_args(argv)

    coqc = find_coqc()
    vo = ROOT / "formal/rocq/theories/F2.vo"
    if not coqc or not vo.exists():
        print("NOT RUN: coqc or compiled Nox.F2 absent "
              f"(coqc={coqc}, F2.vo exists={vo.exists()})")
        return 3

    rng = random.Random(args.seed)
    gen = Gen(rng)
    checks = []          # Coq bool terms
    n_genuine = n_mutant = 0
    mutant_by_class = {}
    for _ in range(args.programs):
        prog = gen.program()
        bs = encode_program(prog)
        expected = "[" + "; ".join(coq_instr(i) for i in prog) \
            + "]"
        checks.append(
            f"(match parse_ir_text {coq_bytes(bs)} with\n"
            f"     | Some is => (length is =? length {expected})%nat\n"
            f"         && forallb (fun p => rinstr_eqb (fst p) "
            f"(snd p)) (combine is {expected})\n"
            f"     | None => false end)")
        n_genuine += 1
        for cls, mbs in make_mutants(gen, prog):
            checks.append(
                f"(match parse_ir_text {coq_bytes(mbs)} with\n"
                f"     | Some _ => false | None => true end)")
            n_mutant += 1
            mutant_by_class[cls] = \
                mutant_by_class.get(cls, 0) + 1

    src = ("Require Import List Bool Arith ZArith.\n"
           "Import ListNotations.\n"
           "Open Scope nat_scope.\n"
           "Require Import Nox.Core Nox.RealIR Nox.F2.\n"
           "Definition item25a_checks : list bool := [\n"
           + ";\n".join(checks) + "].\n"
           "Eval vm_compute in "
           "(forallb (fun b => b) item25a_checks, "
           "length item25a_checks, "
           "length (filter (fun b => negb b) "
           "item25a_checks)).\n")

    stage = Path(tempfile.mkdtemp(prefix="item25a-f2-"))
    try:
        batch = stage / "Item25aBatch.v"
        batch.write_text(src)
        r = subprocess.run(
            [coqc, "-Q", str(ROOT / "formal/rocq/theories"),
             "Nox", str(batch)],
            capture_output=True, text=True, timeout=600)
        out = r.stdout + r.stderr
        print(out.strip()[-500:])
        if r.returncode != 0:
            print("FAIL: coqc batch error")
            return 1
        total = n_genuine + n_mutant
        ok = f"(true, {total}%nat, 0%nat)" in out.replace(
            " ", " ").replace("\n", " ") or \
            ("true" in out and f"{total}%nat" in out
             and "0%nat" in out)
        print(f"genuine={n_genuine} mutants={n_mutant} "
              f"by_class={mutant_by_class} total_checks={total}")
        if not ok:
            print("FAIL: not all checks passed "
                  "(see vm_compute result above)")
            return 1
        print(f"PASS: {n_genuine}/{n_genuine} genuine "
              f"accepted exactly, {n_mutant}/{n_mutant} "
              "mutants rejected")
        return 0
    finally:
        if not args.keep_stage:
            shutil.rmtree(stage, ignore_errors=True)
        else:
            print(f"stage kept at {stage}")


if __name__ == "__main__":
    sys.exit(main())
