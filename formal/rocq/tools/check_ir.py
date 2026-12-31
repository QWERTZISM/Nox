#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""check_ir.py -- opt-in prototype: check one Nox program's real
frontend IR against a model program with Nox.RealIR.check_real.

Usage: check_ir.py FILE.nx MODEL.json [--nxc PATH] [--coqc PATH]

MODEL.json encoding (mirrors the f1_refine.py generator's internal
representation):
  {"xs": [Z, ...], "stmts": [stmt, ...]}
  stmt := ["let", x, expr] | ["assign", x, expr] | ["print", expr]
        | ["defer", id] | ["panic"]
  expr := ["lit", n] | ["var", x]
        | ["add"|"sub"|"mul"|"div"|"rem", a, b]
        | ["neg", a] | ["index", i] | ["index", [Z, ...], i]
x and id are nat ids (var ids are int declaration order 0..; the
array is not a model var).  ["index", i] indexes the top-level xs;
the explicit-array form must repeat xs exactly.  Example:
  {"xs": [10, 20],
   "stmts": [["let", 0, ["index", ["lit", 1]]],
             ["defer", 7],
             ["print", ["add", ["var", 0], ["lit", 1]]]]}
for
  let xs: int[2] = [10, 20];
  let a: int = xs[1];
  defer print(7);
  print(a + 1);

The tool runs `nxc-self ir FILE.nx`, translates @main to a rinstr
list (differential/f1_refine.py: translate_ir), then vm_computes
in Coq: check_real xs p instrs, r_obs (rexec rinit instrs) and
s_obs (exec (prog_fuel p) (mkState [] [] [] [] []) [SBlock p]).
It prints the verdict and per-stage timing in ms
(frontend / translate / coq).  Exit 0 = accept (check_real true
and r_obs = s_obs), 1 = reject, 2 = error (bad model, frontend
failure, translator error on IR outside the F1 subset, or
Nox.RealIR not compiled / coqc absent).  This is a prototype
checker invocation, not a proof: the translator is unproved
Python and the model must be supplied by the caller.
"""
import argparse, json, os, shutil, subprocess, sys, tempfile, time
from pathlib import Path

HERE = Path(__file__).resolve()
ROCQ = HERE.parents[1]                    # formal/rocq
ROOT = HERE.parents[3]                    # work/
sys.path.insert(0, str(ROCQ / "differential"))
import f1_refine as f1                    # noqa: E402


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("source", help="FILE.nx in the F1 subset")
    ap.add_argument("model", help="MODEL.json (see module docstring)")
    ap.add_argument("--nxc", default=os.environ.get(
        "NXC_SELF", str(ROOT / "nxc-self")))
    ap.add_argument("--coqc", default="")
    args = ap.parse_args(argv)

    try:
        xs, stmts = f1.model_from_json(
            json.loads(Path(args.model).read_text()))
    except (OSError, ValueError) as e:
        print(f"check_ir: error: bad model: {e}", file=sys.stderr)
        return 2

    t0 = time.perf_counter()
    try:
        r = subprocess.run([args.nxc, "ir", args.source],
                           capture_output=True, text=True, timeout=120)
    except (OSError, subprocess.TimeoutExpired) as e:
        print(f"check_ir: error: frontend: {e}", file=sys.stderr)
        return 2
    t_front = (time.perf_counter() - t0) * 1000
    if r.returncode != 0:
        print(f"check_ir: error: nxc-self ir failed:\n"
              f"{(r.stdout + r.stderr)[-1000:]}", file=sys.stderr)
        return 2

    t0 = time.perf_counter()
    try:
        instrs = f1.translate_ir(r.stdout)
    except f1.TranslatorError as e:
        print(f"check_ir: error: translator: {e}", file=sys.stderr)
        return 2
    t_trans = (time.perf_counter() - t0) * 1000

    if args.coqc:
        os.environ["NIX_COQC"] = args.coqc
        f1.COQC_CANDIDATES[0] = args.coqc
    item = {"xs": xs, "stmts": stmts, "instrs": instrs, "mutants": []}
    stage = Path(tempfile.mkdtemp(prefix="check_ir_"))
    t0 = time.perf_counter()
    try:
        results, _ = f1.run_coq_batch([item], chunk=1, stage=stage)
    except RuntimeError as e:
        print(f"check_ir: error: {e}", file=sys.stderr)
        return 2
    finally:
        shutil.rmtree(stage, ignore_errors=True)
    t_coq = (time.perf_counter() - t0) * 1000

    res = results[0]
    obs_equal = res["r_obs"] == res["s_obs"]
    accept = res["check"] is True and obs_equal
    print(f"check_ir: {'ACCEPT' if accept else 'REJECT'} "
          f"check_real={str(res['check']).lower()} "
          f"obs_equal={str(obs_equal).lower()} "
          f"rinstr={len(instrs)} "
          f"frontend_ms={t_front:.1f} translate_ms={t_trans:.1f} "
          f"coq_ms={t_coq:.1f}")
    if not obs_equal:
        print(f"check_ir: r_obs={res['r_obs']!r}", file=sys.stderr)
        print(f"check_ir: s_obs={res['s_obs']!r}", file=sys.stderr)
    return 0 if accept else 1


if __name__ == "__main__":
    sys.exit(main())
