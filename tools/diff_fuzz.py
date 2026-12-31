#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Cross-backend differential fuzzing for Nox (item 12, child C).

Generates deterministic, seeded, valid Nox programs (straight-line integer
arithmetic incl. checked ops, bounded branches/loops, fixed arrays, simple
strings, print trace) and compiles+runs each program under several
configurations, comparing stdout and exit code exactly.

Configurations cross three axes that exist in this tree:
  * frontend:  nxc-self (self-hosted frontend) vs nixc (C seed frontend)
  * opt level: -O0 vs -O2
  * LLVM:      default embedded soname (libLLVM.so.19.1, LLVM 19.1.1 per
               .nix-build-config) vs NIX_LLVM_LIB=libLLVM-17.so.1 (LLVM 17;
               src/backend.c dlopens $NIX_LLVM_LIB first when set)

Soundness of the generator: no time/random/address/environment input, no
imports, no floating-point except exact binary fractions, divisors are
provably non-zero and shift amounts provably in range except in an explicit
deliberate-panic tail. Checked-arithmetic overflow / division by zero /
index-out-of-bounds panics (exit 101) are valid comparable outcomes: stdout
up to the panic plus the exit code must match exactly. stderr is NOT
compared (panic backtraces contain addresses/offsets that legitimately
differ between backends).

A program rejected by every configuration is a generator bug
(generator_invalid), not a pass. A program accepted by some configurations
and rejected by others is a mismatch.

Scale gates (NOT met; this tool only contributes exact counts toward them):
1M fuzz inputs, 100k differential programs, 50k interpreter programs.
This tool has no interpreter configuration, so it contributes 0 toward the
interpreter gate and says so in its summary.

Usage:
  diff_fuzz.py [--seed N] [--count N] [--configs a,b,c] [--jobs N]
               [--tree DIR] [--out DIR]
Summary JSON is printed to stdout; progress goes to stderr.
Exit: 0 = no mismatches/invalid, 1 = mismatches or generator-invalid,
      2 = fewer than two configurations available.
"""
import argparse
import collections
import hashlib
import json
import os
import random
import subprocess
import sys
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

# name -> (compiler binary relative to tree, opt flag, extra env, axis label)
CONFIGS = {
    "self-O0-llvm19": ("nxc-self", "-O0", {}, "self-hosted frontend, -O0, LLVM 19.1.1 (default soname)"),
    "self-O2-llvm19": ("nxc-self", "-O2", {}, "self-hosted frontend, -O2, LLVM 19.1.1 (default soname)"),
    "self-O0-llvm17": ("nxc-self", "-O0", {"NIX_LLVM_LIB": "libLLVM-17.so.1"},
                       "self-hosted frontend, -O0, LLVM 17 via NIX_LLVM_LIB"),
    "self-O2-llvm17": ("nxc-self", "-O2", {"NIX_LLVM_LIB": "libLLVM-17.so.1"},
                       "self-hosted frontend, -O2, LLVM 17 via NIX_LLVM_LIB"),
    "seed-O0-llvm19": ("nixc", "-O0", {}, "C seed frontend (nixc), -O0, LLVM 19.1.1 (default soname)"),
    "seed-O2-llvm19": ("nixc", "-O2", {}, "C seed frontend (nixc), -O2, LLVM 19.1.1 (default soname)"),
    "seed-O2-llvm17": ("nixc", "-O2", {"NIX_LLVM_LIB": "libLLVM-17.so.1"},
                       "C seed frontend (nixc), -O2, LLVM 17 via NIX_LLVM_LIB"),
    "hybrid-O2-llvm19": ("nxc-hybrid", "-O2", {}, "hybrid frontend, -O2, LLVM 19.1.1 (default soname)"),
}
DEFAULT_CONFIGS = ["self-O0-llvm19", "self-O2-llvm19", "self-O2-llvm17", "seed-O2-llvm19"]

SCALE_GATES = {"fuzz_inputs": 1_000_000, "differential_programs": 100_000,
               "interpreter_programs": 50_000}


# ---------------------------------------------------------------- generator

class Gen:
    """One deterministic program. All state derives from (seed, index)."""

    def __init__(self, seed, index):
        self.seed, self.index = seed, index
        self.rng = random.Random((seed * 1_000_003 + index * 97_409) & 0x7FFFFFFF)
        self.lines = []
        self.vars = ["a", "b", "c"]          # int variables in scope
        self.n_arr = self.rng.choice([3, 4, 5, 6])
        self.has_struct = self.rng.random() < 0.5
        self.has_enum = self.rng.random() < 0.5
        self.panic_tail = self.rng.random() < 0.15

    # -- expression helpers (fully parenthesised; int-typed) --
    def atom(self, depth):
        r = self.rng
        roll = r.random()
        if roll < 0.45:
            return r.choice(self.vars)
        if roll < 0.65:
            # Cast literal atoms: the C seed types a bare literal as
            # long long and rejects e.g. (19 * a) / (~45) / (0 + a) with
            # int operands, while nxc-self coerces. (int)(...) is the
            # common subset; the divergence itself is reported separately.
            return f"(int)({r.randrange(-50, 51)})"
        if roll < 0.75:
            return f"xs[{r.randrange(self.n_arr)}]"
        if roll < 0.85 and depth > 0:
            return f"h1({self.expr(depth - 1)})"
        if roll < 0.92:
            return f"(int)(big / {r.choice([1000000, 1000000000, 7, 13])})"
        return f"(int)({r.choice([0, 1, -1, 2, 100, 255, 1000, -1000])})"

    def expr(self, depth=2):
        r = self.rng
        if depth <= 0 or r.random() < 0.3:
            return self.atom(depth)
        roll = r.random()
        if roll < 0.45:
            op = r.choice(["+", "-", "*"])
            return f"({self.expr(depth - 1)} {op} {self.expr(depth - 1)})"
        if roll < 0.58:
            # Divisor provably in 2..14: (e % 7) is in -6..6, +8 shifts it.
            op = r.choice(["/", "%"])
            return f"({self.expr(depth - 1)} {op} (({self.expr(depth - 1)} % 7) + 8))"
        if roll < 0.72:
            op = r.choice(["&", "|", "^"])
            return f"({self.expr(depth - 1)} {op} {r.choice([7, 15, 31, 255, 1023])})"
        if roll < 0.82:
            op = r.choice(["<<", ">>"])
            # Mask the shifted value first so << cannot overflow int.
            return f"(({self.expr(depth - 1)} & 255) {op} {r.randrange(0, 13)})"
        if roll < 0.90:
            return f"(~{self.expr(depth - 1)})"
        if roll < 0.96:
            return f"h2({self.expr(depth - 1)}, {self.expr(depth - 1)})"
        return f"(-{self.expr(depth - 1)})"

    def bool_expr(self, depth=1):
        r = self.rng
        roll = r.random()
        if depth > 0 and roll < 0.25:
            op = r.choice(["&&", "||"])
            return f"({self.bool_expr(depth - 1)} {op} {self.bool_expr(depth - 1)})"
        if roll < 0.35:
            return f"(!({self.bool_expr(0)}))"
        if roll < 0.45:
            return r.choice(["t", "(!t)"])
        op = r.choice(["<", "<=", ">", ">=", "==", "!="])
        return f"({self.expr(1)} {op} {self.expr(1)})"

    def stmt(self, kind):
        r = self.rng
        if kind == 0:
            return [f"print({self.expr()});"]
        if kind == 1:
            v = r.choice(self.vars)
            # Clamp reassignment so values stay bounded and the trace runs on.
            return [f"{v} = ({self.expr()} % 1000);", f"print({v});"]
        if kind == 2:
            v = r.choice(self.vars)
            return [f"if {self.bool_expr()} {{ print({self.expr()}); {v} = ({v} % 97) + {r.randrange(0, 10)}; }}"
                    f" else {{ print({self.expr()}); }}",
                    f"print({v});"]
        if kind == 3:
            k = r.randrange(2, 12)
            skip = r.randrange(0, k)
            body = (f"if j == {skip} {{ continue; }} "
                    f"acc = acc + (j * {r.randrange(1, 9)}) + (long long){r.choice(self.vars)};")
            return [f"for j in range(0, {k}) {{ {body} }}", "print(acc);"]
        if kind == 4:
            k = r.randrange(2, 10)
            v = r.choice(self.vars)
            return [f"let w{self._uid()}:int=0;",
                    f"while w{self._last} < {k} {{ {v} = (({v} + w{self._last}) % 251); "
                    f"w{self._last} = w{self._last} + 1; }}",
                    f"print({v});"]
        if kind == 5:
            i, j = r.randrange(self.n_arr), r.randrange(self.n_arr)
            return [f"xs[{i}] = (xs[{i}] + {self.expr(1)}) % 500;",
                    f"print(xs[{i}] + xs[{j}]);"]
        if kind == 6:
            s2 = r.choice(["alpha", "beta", "gamma", "Nox", "hello", "zz"])
            return [f'print(s == "{s2}");', f'print(s < "{s2}");', "print(s);"]
        if kind == 7:
            return [f"print(big + {r.randrange(-1000, 1001)});",
                    f"print(big / {r.choice([3, 7, 1000000])});",
                    f"print(big % {r.choice([97, 1009, 7])});"]
        if kind == 8:
            return ["print(u);", f"print(u - {r.randrange(1, 1000)});",
                    "print(u % (unsigned int)97);",
                    f"print(u >> {r.randrange(1, 20)});"]
        if kind == 9:
            return [f"print({self.bool_expr()});",
                    # Short-circuit guard: division must not execute when a==0.
                    "print(a != 0 && ((int)1000 / (a % 7 + 8)) > 2);"]
        if kind == 10 and self.has_struct:
            return [f"p.x = (p.x + {r.randrange(-20, 21)}) % 500;",
                    "print(p.x + p.y);", "print(p.x - p.y);"]
        if kind == 11 and self.has_enum:
            return ["switch e { case En.A: { print(11); } case En.B: { print(22); } "
                    "case En.C: { print(33); } }"]
        if kind == 12:
            d = r.choice(["0.5", "1.5", "2.25", "-0.75", "10.5"])
            return [f"let d{self._uid()}:double={d};",
                    f"print(d{self._last} * 2.0);", f"print(d{self._last} + 0.25);"]
        if kind == 13:
            return ["print((int)ch + " + str(r.randrange(0, 30)) + ");",
                    f"print(h1({self.expr(1)}));"]
        # kind 14 / fallthrough: edge-value prints that must not panic
        return ["print(edge);", "print(edge - 1);", "print(low);", "print(low + 1);"]

    _counter = 0

    def _uid(self):
        self._counter += 1
        self._last = self._counter
        return self._counter

    def program(self):
        r = self.rng
        self._counter = 0
        out = [f"// diff_fuzz seed={self.seed} index={self.index}"]
        if self.has_struct:
            out.append("struct Pt { x:int; y:int; }")
        if self.has_enum:
            out.append("enum En { A, B, C }")
        # Functions before any top-level statement (nxc-self rejects a
        # function definition after top-level statements; nixc accepts it --
        # that divergence class is documented in the item-12 report, the
        # generator stays in the common subset).
        k1, k2 = r.randrange(1, 20), r.randrange(1, 20)
        out.append(f"function h1(n:int):int {{ if n < 0 {{ return (0 - n) + {k1}; }} "
                   f"return n + {k1}; }}")
        out.append(f"function h2(x:int, y:int):int {{ let t:int = (x % 100) * {k2} + (y % 100); "
                   f"if t > 500 {{ return t - 500; }} return t; }}")
        out.append("function fact(n:int):int { if n <= 1 { return 1; } "
                   "return n * fact(n - 1); }")
        a, b, c = (r.randrange(-100, 101) for _ in range(3))
        out.append(f"let a:int={a};")
        out.append(f"let b:int={b};")
        out.append(f"let c:int={c};")
        out.append(f"let big:long long={r.randrange(-9_000_000_000, 9_000_000_001)};")
        out.append(f"let u:unsigned int={r.choice([4294967295, 4000000000, 2147483648, 123456789])};")
        out.append(f'let s="{r.choice(["alpha", "beta", "gamma", "Nox", "hello"])}";')
        out.append("let t:bool=" + r.choice(["true", "false"]) + ";")
        arr = ",".join(str(r.randrange(-50, 51)) for _ in range(self.n_arr))
        out.append(f"let xs:int[{self.n_arr}]=[{arr}];")
        out.append("let acc:long long=0;")
        out.append("let edge:int=2147483647;")
        out.append("let low:int=-2147483647 - 1;")
        out.append(f"let ch:char='{r.choice('ABCXYZaz09')}';")
        if self.has_struct:
            out.append(f"let p=Pt({r.randrange(-50, 51)},{r.randrange(-50, 51)});")
        if self.has_enum:
            out.append(f"let e=En.{r.choice(['A', 'B', 'C'])};")
        out.append(f"print(fact({r.randrange(0, 9)}));")
        for _ in range(r.randrange(8, 17)):
            out.extend(self.stmt(r.randrange(15)))
        if self.panic_tail:
            out.append("print(777001);")
            out.append(r.choice([
                "print(edge + 1);",                 # signed overflow
                "print(low - 1);",                  # signed underflow
                "print(edge * 2);",                 # multiplication overflow
                "let z:int=0;\nprint(a / z);",      # division by zero
                "let z:int=0;\nprint(a % z);",      # modulo by zero
                f"print(xs[{self.n_arr + r.randrange(0, 5)}]);",  # OOB index
                "print(u + (unsigned int)1);",      # may or may not overflow
            ]))
            out.append("print(777002);")
        else:
            out.append("print(777000);")
            out.append("print(acc);")
            out.append("print(a + b + c);")
        return "\n".join(out) + "\n"


def generate_program(seed, index):
    return Gen(seed, index).program()


# ---------------------------------------------------------------- execution

def _run(argv, timeout, cwd, env_extra):
    env = dict(os.environ)
    env.update(env_extra)
    try:
        p = subprocess.run(argv, cwd=cwd, env=env, timeout=timeout,
                           stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        return p.returncode, p.stdout, p.stderr
    except subprocess.TimeoutExpired as e:
        return "timeout", e.stdout or b"", e.stderr or b""
    except OSError as e:
        return "spawn_error", b"", str(e).encode()


def probe_config(tree, name, timeout=30):
    """Build+run a trivial program; return (available, reason)."""
    compiler, opt, env_extra, _label = CONFIGS[name]
    exe = Path(tree) / compiler
    if not exe.is_file() or not os.access(exe, os.X_OK):
        return False, f"compiler {compiler} missing/not executable in tree"
    for attempt in range(2):
        with tempfile.TemporaryDirectory(prefix="diff_fuzz_probe_") as d:
            src = Path(d) / "probe.nx"
            src.write_text("print(42);\n")
            rc, so, se = _run([str(exe), "build", str(src), opt, "-o", str(Path(d) / "probe")],
                              timeout, tree, env_extra)
            if rc != 0:
                reason = f"probe build rc={rc}: {se.decode('utf-8', 'replace')[-300:]}"
                continue
            rc, so, se = _run([str(Path(d) / "probe")], timeout, tree, env_extra)
            if rc == 0 and so == b"42\n":
                return True, "probe build+run ok (print(42))"
            reason = f"probe run rc={rc} stdout={so!r}"
    return False, reason


def run_program(tree, name, src_path, workdir, compile_timeout, run_timeout):
    """Return outcome dict for one (program, config)."""
    compiler, opt, env_extra, _label = CONFIGS[name]
    exe = Path(tree) / compiler
    binary = Path(workdir) / f"bin_{name}"
    if binary.exists():
        binary.unlink()  # driver refuses to overwrite an existing output
    rc, so, se = _run([str(exe), "build", str(src_path), opt, "-o", str(binary)],
                      compile_timeout, tree, env_extra)
    if rc != 0:
        kind = "compile_timeout" if rc == "timeout" else (
            "spawn_error" if rc == "spawn_error" else "compile_error")
        return {"kind": kind, "rc": rc if isinstance(rc, int) else None,
                "stdout": "", "stderr_tail": se.decode("utf-8", "replace")[-400:]}
    rc, so, se = _run([str(binary)], run_timeout, tree, env_extra)
    if rc == "timeout":
        return {"kind": "run_timeout", "rc": None,
                "stdout": so.decode("utf-8", "replace"),
                "stderr_tail": se.decode("utf-8", "replace")[-400:]}
    if rc == "spawn_error":
        return {"kind": "spawn_error", "rc": None, "stdout": "",
                "stderr_tail": se.decode("utf-8", "replace")[-400:]}
    return {"kind": "ran", "rc": rc, "stdout": so.decode("utf-8", "replace"),
            "stderr_tail": se.decode("utf-8", "replace")[-400:]}


def _outcome_key(outcome):
    # stderr deliberately excluded (panic backtraces carry addresses).
    # Compile-error diagnostics legitimately differ between frontends, so
    # only the class is compared for them.
    if outcome["kind"] == "compile_error":
        return ("compile_error",)
    return (outcome["kind"], outcome["rc"], outcome["stdout"])


def run_campaign(tree=ROOT, seed=20261228, count=80, configs=None, jobs=4,
                 out_dir=None, compile_timeout=30, run_timeout=10, progress=False):
    tree = Path(tree)
    configs = list(configs or DEFAULT_CONFIGS)
    unknown = [c for c in configs if c not in CONFIGS]
    if unknown:
        raise ValueError(f"unknown configs {unknown}; known: {sorted(CONFIGS)}")
    t0 = time.time()
    availability = {}
    for name in configs:
        ok, reason = probe_config(tree, name)
        availability[name] = {"available": ok, "reason": reason,
                              "label": CONFIGS[name][3]}
    available = [c for c in configs if availability[c]["available"]]
    summary = {
        "tool": "tools/diff_fuzz.py",
        "seed": seed, "count_requested": count,
        "configs_requested": configs, "config_availability": availability,
        "configs_run": available,
    }
    if len(available) < 2:
        summary.update({"error": "fewer than two configurations available",
                        "programs": 0, "mismatches": [], "generator_invalid": []})
        return summary

    programs = [generate_program(seed, i) for i in range(count)]
    corpus_sha = hashlib.sha256("".join(
        hashlib.sha256(p.encode()).hexdigest() for p in programs).encode()).hexdigest()

    def work(index):
        with tempfile.TemporaryDirectory(prefix=f"diff_fuzz_{index}_") as d:
            src = Path(d) / "prog.nx"
            src.write_text(programs[index])
            outcomes = {name: run_program(tree, name, src, d,
                                          compile_timeout, run_timeout)
                        for name in available}
        return index, outcomes

    mismatches, generator_invalid = [], []
    exit_hist = collections.Counter()
    panic_programs = 0
    builds = runs = 0
    with ThreadPoolExecutor(max_workers=max(1, jobs)) as ex:
        for index, outcomes in ex.map(work, range(count)):
            builds += len(available)
            runs += sum(1 for o in outcomes.values() if o["kind"] == "ran")
            keys = {name: _outcome_key(o) for name, o in outcomes.items()}
            if all(k == ("compile_error",) for k in keys.values()):
                generator_invalid.append({
                    "index": index, "seed": seed,
                    "stderr_tail": outcomes[available[0]]["stderr_tail"]})
                continue
            first = outcomes[available[0]]
            if first["kind"] == "ran":
                exit_hist[str(first["rc"])] += 1
                if first["rc"] == 101:
                    panic_programs += 1
            if len(set(keys.values())) > 1:
                kinds = {o["kind"] for o in outcomes.values()}
                cls = ("compile_disagree" if "compile_error" in kinds else
                       "timeout" if any("timeout" in k for k in kinds) else
                       "output_or_exit")
                mismatches.append({
                    "index": index, "seed": seed, "class": cls,
                    "outcomes": {n: {"kind": o["kind"], "rc": o["rc"],
                                     "stdout": o["stdout"][:2000],
                                     "stderr_tail": o["stderr_tail"]}
                                 for n, o in outcomes.items()}})
            if progress and (index + 1) % 50 == 0:
                print(f"diff_fuzz: {index + 1}/{count} programs", file=sys.stderr)

    if out_dir:
        out = Path(out_dir)
        out.mkdir(parents=True, exist_ok=True)
        for m in mismatches:
            (out / f"mismatch_seed{seed}_idx{m['index']}.nx").write_text(
                programs[m["index"]])
        for g in generator_invalid:
            (out / f"generator_invalid_seed{seed}_idx{g['index']}.nx").write_text(
                programs[g["index"]])

    summary.update({
        "programs": count,
        "builds": builds,
        "runs": runs,
        "config_pairs_per_program": len(available),
        "mismatch_count": len(mismatches),
        "mismatches": mismatches,
        "generator_invalid_count": len(generator_invalid),
        "generator_invalid": generator_invalid,
        "panic_exit101_programs": panic_programs,
        "exit_code_histogram_first_config": dict(sorted(exit_hist.items())),
        "corpus_sha256": corpus_sha,
        "wall_s": round(time.time() - t0, 2),
        "scale_gates": {
            "differential": {"this_campaign_programs": count,
                             "gate": SCALE_GATES["differential_programs"],
                             "fraction_of_gate": count / SCALE_GATES["differential_programs"],
                             "gate_met_by_this_campaign": count >= SCALE_GATES["differential_programs"]},
            "fuzz": {"this_campaign_generated_programs": count,
                     "gate": SCALE_GATES["fuzz_inputs"],
                     "fraction_of_gate": count / SCALE_GATES["fuzz_inputs"],
                     "gate_met_by_this_campaign": count >= SCALE_GATES["fuzz_inputs"],
                     "note": "generated valid programs; count toward the fuzz "
                             "gate only if the parent ledger credits them as fuzz inputs"},
            "interpreter": {"this_campaign_programs": 0,
                            "gate": SCALE_GATES["interpreter_programs"],
                            "fraction_of_gate": 0.0,
                            "gate_met_by_this_campaign": False,
                            "note": "no interpreter configuration in this tool"},
        },
    })
    if out_dir:
        (Path(out_dir) / "summary.json").write_text(json.dumps(summary, indent=1))
    return summary


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--seed", type=int, default=20261228)
    ap.add_argument("--count", type=int, default=80)
    ap.add_argument("--configs", default=",".join(DEFAULT_CONFIGS),
                    help="comma-separated config names, or 'all'. Known: "
                         + ",".join(sorted(CONFIGS)))
    ap.add_argument("--jobs", type=int, default=4)
    ap.add_argument("--tree", default=str(ROOT))
    ap.add_argument("--out", default=None,
                    help="directory to save mismatch/invalid programs + summary.json")
    ap.add_argument("--compile-timeout", type=float, default=30)
    ap.add_argument("--run-timeout", type=float, default=10)
    a = ap.parse_args(argv)
    configs = sorted(CONFIGS) if a.configs == "all" else [
        c.strip() for c in a.configs.split(",") if c.strip()]
    summary = run_campaign(tree=a.tree, seed=a.seed, count=a.count,
                           configs=configs, jobs=a.jobs, out_dir=a.out,
                           compile_timeout=a.compile_timeout,
                           run_timeout=a.run_timeout, progress=True)
    print(json.dumps(summary, indent=1))
    if "error" in summary:
        return 2
    return 1 if summary["mismatch_count"] or summary["generator_invalid_count"] else 0


if __name__ == "__main__":
    sys.exit(main())
