#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Item 25 tranche F differential tests for StdTools.v models.

The Rocq file formal/rocq/theories/StdTools.v proves
contracts of MODELS.  This test checks the models against
the real artifacts where feasible:

- Vector push/at/get, HashMap put/get (insert vs replace),
  sort_stable sorted+permutation, String append/length/
  byte_at: seeded random cases compiled with ./nxc-self
  and compared line-for-line with a Python oracle.
- nx effects analyzer (tools/tooling/effects.py): pure,
  transitive, unknown=top, unsafe=top, extern=top.
- c2nix transpiler: defined program preserves value,
  unsigned wraps exactly (wrapping_add), signed overflow
  is a labelled divergence and traps (exit 101) in Nox.
- safety profile: unproven site warns non-strict / errors
  strict, allocation / explicit panic / unbounded loop /
  recursion always error, unsafe inventoried and errors
  only with --forbid-unsafe.
- WCET: bounded loop gives a number, unknown loop and
  unknown call give UNBOUNDED with total_cycles None
  (never a number).

Run from the work/ root:  python3 tests/item25f_stdtools.py
"""
import json
import random
import shutil
import subprocess
import sys
import tempfile
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
from tooling.effects import ALL_EFFECTS, analyze_text  # noqa: E402

checks = 0
failures = []
diff_cases = 0


def check(name, ok, detail=""):
    global checks
    checks += 1
    if not ok:
        failures.append(f"{name}: {detail}")
        print(f"FAIL {name}: {detail}")


def run(cmd, cwd=None, timeout=180):
    return subprocess.run(cmd, capture_output=True, text=True,
                          timeout=timeout, cwd=cwd)


# ------------------------------------------------------------ stdlib
def stdlib_program_and_expected():
    global diff_cases
    rng = random.Random(20261228)
    lines = ['import "std/vector.nx";',
             'import "std/hashmap.nx";',
             'import "std/sort.nx";',
             'import "std/string.nx";']
    expected = []

    # Vector push/at/get + sort_stable on the same data.
    for case in range(40):
        n = rng.randint(0, 9)
        vals = [rng.randint(-50, 50) for _ in range(n)]
        diff_cases += 1
        v = f"v{case}"
        lines.append(f"let {v}=Vector<long long>();")
        for x in vals:
            lines.append(f"{v}.push({x});")
        ats = ",".join(f"{v}.at({i})" for i in range(n))
        lines.append(f"let go{case}={v}.get({n});")
        lines.append(f"let gn{case}={v}.get(-1);")
        lines.append(
            f'print("vec{case}",{v}.length()'
            + (f",{ats}" if ats else "")
            + f",go{case}.is_none(),gn{case}.is_none());")
        expected.append(
            f"vec{case} {n} " + " ".join(str(x) for x in vals)
            + (" " if vals else "") + "true true")
        # Sort a clone: sorted output must be a permutation.
        s = f"s{case}"
        lines.append(
            f"let {s}=sort_stable<long long>({v}.clone());")
        sats = ",".join(f"{s}.at({i})" for i in range(n))
        lines.append(
            f'print("sort{case}",{s}.length()'
            + (f",{sats}" if sats else "")
            + f",is_sorted<long long>({s}.clone()));")
        sv = sorted(vals)
        assert Counter(sv) == Counter(vals)
        expected.append(
            f"sort{case} {n} " + " ".join(str(x) for x in sv)
            + (" " if sv else "") + "true")

    # HashMap put (insert/replace) / get.
    for case in range(40):
        diff_cases += 1
        m = f"m{case}"
        lines.append(f"let {m}=HashMap<long long,long long>();")
        oracle = {}
        ops = []
        for _ in range(rng.randint(1, 8)):
            k = rng.randint(0, 5)
            val = rng.randint(-99, 99)
            inserted = k not in oracle
            oracle[k] = val
            ops.append((k, val, inserted))
        for j, (k, val, inserted) in enumerate(ops):
            lines.append(
                f'print("put{case}_{j}",{m}.put({k},{val}));')
            expected.append(
                f"put{case}_{j} {'true' if inserted else 'false'}")
        for k in range(7):
            lines.append(f"let mg{case}_{k}={m}.get({k});")
            lines.append(
                f'print("get{case}_{k}",mg{case}_{k}.is_none(),'
                f"{m}.get_or({k},-999),{m}.length());")
            expected.append(
                f"get{case}_{k} "
                f"{'true' if k not in oracle else 'false'} "
                f"{oracle.get(k, -999)} {len(oracle)}")

    # String append / length / byte_at (ASCII only).
    for case in range(20):
        diff_cases += 1
        a = "".join(rng.choice("abcxyz") for _ in range(rng.randint(0, 5)))
        b = "".join(rng.choice("defuvw") for _ in range(rng.randint(0, 5)))
        full = a + b
        st = f"st{case}"
        lines.append(f'let {st}=String.from("{a}");')
        lines.append(f'{st}.append("{b}");')
        bytes_at = ",".join(f"{st}.byte_at({i})"
                            for i in range(len(full)))
        lines.append(
            f'print("str{case}",{st}.length()'
            + (f",{bytes_at}" if bytes_at else "") + ");")
        expected.append(
            f"str{case} {len(full)}"
            + (" " + " ".join(str(ord(c)) for c in full)
               if full else ""))
    return "\n".join(lines) + "\n", expected


def test_stdlib(tmp):
    shutil.copytree(ROOT / "std", tmp / "std",
                    ignore=shutil.ignore_patterns("*.o"))
    code, expected = stdlib_program_and_expected()
    src = tmp / "stdtools_diff.nx"
    exe = tmp / "stdtools_diff.bin"
    src.write_text(code)
    build = run([str(ROOT / "nxc-self"), "build", str(src),
                 "-O2", "-o", str(exe)], cwd=tmp)
    check("stdlib program builds", build.returncode == 0,
          build.stdout + build.stderr)
    if build.returncode != 0:
        return
    proc = run([str(exe)], cwd=tmp, timeout=60)
    got = proc.stdout.strip().splitlines()
    check("stdlib program exit 0", proc.returncode == 0,
          f"exit {proc.returncode} {proc.stderr}")
    check("stdlib trace matches oracle", got == expected,
          f"{len(got)} lines vs {len(expected)} expected; "
          + next((f"line {i}: got {g!r} want {e!r}"
                  for i, (g, e) in enumerate(zip(got, expected))
                  if g != e), "length mismatch"))


# ------------------------------------------------------------ effects
def fn_effects(report, name):
    for entry in report["functions"]:
        if entry["name"] == name:
            return entry
    raise AssertionError(name)


def test_effects():
    global diff_cases
    all_sorted = sorted(ALL_EFFECTS)
    check("effects universe is the modelled 9",
          all_sorted == ["clock", "env", "ffi", "fs", "io",
                         "network", "process", "random",
                         "unsafe"], str(all_sorted))
    cases = [
        ("pure",
         "function add(a:int,b:int):int { return a+b; }\n"
         "function twice(a:int):int { return add(a,a); }\n",
         "twice", [], False),
        ("transitive fs",
         'function load():int { return read_file("cfg"); }\n'
         "function mid():int { return load(); }\n"
         "function top():int { return mid(); }\n",
         "top", ["fs"], False),
        ("unknown is top",
         "function f():int { return mystery_call(1); }\n",
         "f", all_sorted, True),
        ("unsafe is top",
         "function f():int { unsafe { return 1; } }\n",
         "f", all_sorted, False),
        ("extern is top for caller",
         "extern function ext(x:int):int;\n"
         "function f():int { return ext(1); }\n",
         "f", all_sorted, False),
    ]
    for name, src, fname, want, want_unknown in cases:
        diff_cases += 1
        entry = fn_effects(analyze_text(src, "t.nx"), fname)
        check(f"effects {name}",
              entry["effects"] == want
              and entry["unknown"] == want_unknown,
              str(entry))


# ------------------------------------------------------------ transpiler
def transpile(tmp, name, c_code):
    c_src = tmp / f"{name}.c"
    nx_src = tmp / f"{name}.nx"
    report = tmp / f"{name}.json"
    c_src.write_text(c_code)
    proc = run([sys.executable, str(ROOT / "tools" / "c2nix.py"),
                str(c_src), "-o", str(nx_src),
                "--report", str(report)], cwd=tmp)
    rep = json.loads(report.read_text()) if report.exists() else {}
    text = nx_src.read_text() if nx_src.exists() else ""
    return proc, text, rep, nx_src


def build_and_run(tmp, nx_src):
    exe = tmp / (nx_src.stem + ".bin")
    build = run([str(ROOT / "nxc-self"), "build", str(nx_src),
                 "-O2", "-o", str(exe)], cwd=tmp)
    if build.returncode != 0:
        return build, None
    return build, run([str(exe)], cwd=tmp, timeout=60)


def test_transpiler(tmp):
    global diff_cases
    diff_cases += 1
    proc, text, rep, nx_src = transpile(tmp, "defined", """\
#include <stdio.h>
int main(void) {
    int a = 40;
    int b = a + 2;
    unsigned int u = 4294967295u;
    unsigned int w = u + 1u;
    printf("%d %u\\n", b, w);
    return 0;
}
""")
    check("c2nix defined exits 0", proc.returncode == 0,
          proc.stdout + proc.stderr)
    check("c2nix banner labels unsafe",
          "UNSAFE UNTIL CLEANED" in text, text[:200])
    check("c2nix unsigned uses wrapping_add",
          "wrapping_add" in text, text)
    check("c2nix signed divergence labelled",
          any(d.get("kind") == "checked arithmetic"
              for d in rep.get("divergences", [])), str(rep))
    build, proc_run = build_and_run(tmp, nx_src)
    check("transpiled defined builds", build.returncode == 0,
          build.stdout + build.stderr)
    if proc_run is not None:
        check("transpiled defined value preserved, wrap exact",
              proc_run.returncode == 0
              and proc_run.stdout.strip() == "42 0",
              f"exit {proc_run.returncode} out {proc_run.stdout!r}")

    diff_cases += 1
    proc, text, rep, nx_src = transpile(tmp, "overflow", """\
#include <stdio.h>
#include <limits.h>
int main(void) {
    int a = INT_MAX;
    int b = a + 1;
    printf("%d\\n", b);
    return 0;
}
""")
    check("c2nix overflow exits 0 with divergence",
          proc.returncode == 0
          and len(rep.get("divergences", [])) >= 1, str(rep))
    build, proc_run = build_and_run(tmp, nx_src)
    check("transpiled overflow builds", build.returncode == 0,
          build.stdout + build.stderr)
    if proc_run is not None:
        check("signed overflow traps exit 101, never wraps",
              proc_run.returncode == 101,
              f"exit {proc_run.returncode} out {proc_run.stdout!r}")


# ------------------------------------------------------------ safety/wcet
def safety(tmp, name, src, *args):
    path = tmp / f"{name}.nx"
    path.write_text(src)
    proc = run([sys.executable,
                str(ROOT / "tools" / "safety_profile.py"),
                "--json", *args, str(path)], cwd=tmp)
    rep = json.loads(proc.stdout) if proc.stdout.strip() else {}
    return proc, rep


def test_safety(tmp):
    global diff_cases
    diff_cases += 1
    proc, rep = safety(
        tmp, "unproven",
        "function f(a:int, b:int):int { return a / b; }\n")
    check("safety unproven warns, non-strict ok",
          proc.returncode == 0 and rep.get("ok") is True
          and rep["summary"]["panic_unproven"] >= 1, str(rep))
    proc, rep = safety(
        tmp, "unproven_strict",
        "function f(a:int, b:int):int { return a / b; }\n",
        "--strict")
    check("safety unproven errors strict",
          proc.returncode == 1 and rep.get("ok") is False,
          str(rep))

    cases = [
        ("alloc", 'import "std/vector.nx";\n'
                  "function f():int { let v=Vector<long long>();"
                  " v.push(1); return 1; }\n", "SP003"),
        ("explicit_panic",
         'function f():int { panic("boom"); return 1; }\n',
         "SP001"),
        ("unbounded",
         "function f():int { let s:int=0;"
         " while true { s=s+1; } return s; }\n", "SP004"),
        ("recursion",
         "function f(n:int):int { return f(n); }\n", "SP005"),
    ]
    for name, src, rule in cases:
        diff_cases += 1
        proc, rep = safety(tmp, name, src)
        check(f"safety {name} always errors ({rule})",
              proc.returncode == 1 and rep.get("ok") is False
              and any(f["rule"] == rule and f["severity"] == "error"
                      for f in rep.get("findings", [])), str(rep))

    diff_cases += 1
    src = "function f():int { unsafe { return 1; } }\n"
    proc, rep = safety(tmp, "unsafe_inv", src)
    check("safety unsafe inventoried, ok by default",
          proc.returncode == 0 and rep.get("ok") is True
          and rep["summary"]["unsafe_blocks"] == 1, str(rep))
    proc, rep = safety(tmp, "unsafe_forbid", src,
                       "--forbid-unsafe")
    check("safety unsafe errors with --forbid-unsafe",
          proc.returncode == 1 and rep.get("ok") is False,
          str(rep))


def wcet(tmp, name, src):
    path = tmp / f"{name}.nx"
    path.write_text(src)
    proc = run([sys.executable, str(ROOT / "tools" / "wcet.py"),
                "--json", str(path)], cwd=tmp)
    rep = json.loads(proc.stdout) if proc.stdout.strip() else {}
    return proc, rep


def test_wcet(tmp):
    global diff_cases
    diff_cases += 1
    proc, rep = wcet(tmp, "wcet_bounded", """\
function f(x:int):int {
    let s:int=0;
    for i in range(0, 10) { s = s + i; }
    return s;
}
let r=f(1);
""")
    check("wcet bounded loop gives a number",
          proc.returncode == 0 and rep.get("verdict") == "BOUNDED"
          and isinstance(rep.get("total_cycles"), int)
          and rep["total_cycles"] > 0, str(rep))

    for name, src, kind in [
        ("wcet_unknown_loop", """\
function f(n:int):int {
    let s:int=0;
    for i in range(0, n) { s = s + i; }
    return s;
}
let r=f(1);
""", "unknown-loop"),
        ("wcet_unknown_call",
         "function f(x:int):int { return mystery(x); }\n"
         "let r=f(1);\n", "unknown-call"),
        ("wcet_recursion",
         "function f(n:int):int { return f(n); }\n"
         "let r=f(1);\n", None),
    ]:
        diff_cases += 1
        proc, rep = wcet(tmp, name, src)
        kinds = [r.get("kind") for r in rep.get("reasons", [])]
        check(f"wcet {name} UNBOUNDED, never a number",
              proc.returncode == 1
              and rep.get("verdict") == "UNBOUNDED"
              and rep.get("total_cycles") is None
              and (kind is None or kind in kinds),
              f"kinds={kinds} rep={rep}")


def main():
    with tempfile.TemporaryDirectory(prefix="item25f-") as td:
        tmp = Path(td)
        test_stdlib(tmp)
        test_effects()
        test_transpiler(tmp)
        test_safety(tmp)
        test_wcet(tmp)
    print(f"item25f_stdtools: PASS {checks - len(failures)} "
          f"FAIL {len(failures)} diff_cases {diff_cases}")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
