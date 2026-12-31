#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Source-level mutation gate for a pure Nox std module (item 12, child C).

Target (default std/bit.nx): a small pure function module with no imports.
The target is NEVER mutated in place: each mutant is written to a fresh
temporary directory together with a generated oracle program that imports
the mutated copy, compiled, and run.

Mutant operators (sites found by a comment/string-aware scanner):
  arith_swap     + <-> -, * -> /, / -> *, % -> *
  compare_flip   < <-> <=, > <-> >=, == <-> !=
  constant_plus1 integer literal N -> N+1 (huge literals > 10^18 excluded
                 and counted, since N+1 would be a stillborn literal)
  logical_swap   && <-> ||
  bitwise_swap   & <-> |, ^ -> &
  shift_swap     << <-> >>
  panic_drop     panic("..."); statement deleted (dropped bounds check)

Oracle: a print-trace program calling every target function over boundary
cases (rotate counts 0/1/31/32/33/63, popcount edges, bitfield widths
1/8/64, offsets 0/63, signed min/max), whose expected stdout is computed
independently in Python and verified against the unmutated baseline, plus
separate panic probes (one program each, since a panic ends the process)
for every bounds check: baseline must exit 101 after the marker line.

A mutant is killed when its oracle stdout/exit differs from baseline, or
any panic probe stops panicking. Compile failure is stillborn (reported
separately, not counted in the valid-mutant kill rate). Survivors are
triaged: "equivalent" only when a justification is recorded in
KNOWN_EQUIVALENT below, otherwise "uncovered" (the oracle did not
distinguish it; equivalence is NOT claimed).

Usage:
  mutation_gate.py [--count N] [--seed N] [--target std/bit.nx]
                   [--compiler nxc-self] [--opt -O2] [--jobs N] [--out DIR]
Summary JSON to stdout, progress to stderr.
Exit: 0 = gate ran (survivors, if any, are in the summary), 2 = baseline
oracle failed or target/compiler missing.
"""
import argparse
import collections
import json
import os
import random
import re
import subprocess
import sys
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
M32 = (1 << 32) - 1
M64 = (1 << 64) - 1

# (operator, original source snippet) -> justification. Only add an entry
# after manually proving the mutant cannot change observable behaviour.
# Keyed by (operator kind, line, column) in the default target
# std/bit.nx; justifications were verified against the full-site run.
_DEAD_INIT = ("equivalent: initial value is overwritten in both branches "
              "of the following if/else before any use")
_REDUNDANT_GUARD = ("equivalent: width>65 is unreachable as a distinguishing "
                    "case -- width==65 with offset>=0 already trips "
                    "offset+width>64, and offset<0 trips the first check")
KNOWN_EQUIVALENT = {
    ("constant_plus1", 27, 33): _DEAD_INIT,
    ("constant_plus1", 38, 33): _DEAD_INIT,
    ("constant_plus1", 71, 33): _DEAD_INIT,
    ("constant_plus1", 74, 32): _DEAD_INIT,
    ("constant_plus1", 24, 37): _REDUNDANT_GUARD,
    ("constant_plus1", 35, 37): _REDUNDANT_GUARD,
    ("constant_plus1", 73, 37):
        "equivalent: in bitfield_set_signed this mask is only used as "
        "raw & mask before bitfield_set, and raw < 2^width always, so "
        "widening the mask to 2^(width+1)-1 changes nothing",
    ("constant_plus1", 82, 30):
        "equivalent: ((2<<width)+value) & mask == ((1<<width)+value) & "
        "mask for value in the checked signed range; the extra 2^width "
        "bit is masked off by bitfield_set",
}


# ------------------------------------------------------------ Python model

def _rotl32(x, count):
    n = count & 31
    if n == 0:
        return x & M32
    return ((x << n) | (x >> (32 - n))) & M32


def _popcount32(x):
    return bin(x & M32).count("1")


def _mask(width):
    return M64 if width == 64 else (1 << width) - 1


def _bf_get(word, offset, width):
    return (word >> offset) & _mask(width)


def _bf_set(word, offset, width, value):
    m = _mask(width)
    return (word & ~(m << offset)) & M64 | ((value & M64) << offset) & M64


def _bf_get_signed(word, offset, width):
    raw = _bf_get(word, offset, width)
    if width == 64:
        return raw - (1 << 64) if raw >> 63 else raw
    if raw & (1 << (width - 1)):
        return raw - (1 << width)
    return raw


def _bf_set_signed(word, offset, width, value):
    raw = value & _mask(width)
    return _bf_set(word, offset, width, raw)


def oracle_cases():
    """(Nox expression, expected printed value) pairs."""
    cases = []
    for x in (0, 1, 2, 0x80000000, 0xFFFFFFFF, 0x12345678, 0xAAAAAAAA):
        for count in (0, 1, 7, 31, 32, 33, 63):
            if (x + count) % 2 == 0 or count in (0, 31, 32):
                cases.append((f"rotate_left32({x}, {count})", _rotl32(x, count)))
    for x in (0, 1, 2, 3, 255, 0x80000000, 0xFFFFFFFF, 0xAAAAAAAA, 0x12345678):
        cases.append((f"popcount32({x})", _popcount32(x)))
    for word, off, width in ((255, 4, 4), (255, 0, 8), (0xFF00FF00FF00FF00, 8, 16),
                             (M64, 0, 64), (M64, 63, 1), (1 << 63, 63, 1),
                             (0x123456789ABCDEF0, 12, 20), (5, 0, 1), (5, 1, 1),
                             (0, 0, 64), (0xDEADBEEF, 16, 8)):
        cases.append((f"bitfield_get({word}, {off}, {width})",
                      _bf_get(word, off, width)))
    for word, off, width, value in ((0, 4, 4, 15), (M64, 4, 4, 0), (0, 0, 64, M64),
                                    (0, 63, 1, 1), (0xFF00, 8, 8, 0x0F),
                                    (0, 0, 1, 1), (0x1234, 4, 8, 0xAB)):
        cases.append((f"bitfield_set({word}, {off}, {width}, {value})",
                      _bf_set(word, off, width, value)))
    # Width 63/64 negative cases are regression coverage for the
    # cast bug this oracle found in item 12 (fixed in std/bit.nx).
    for word, off, width in ((255, 0, 8), (127, 0, 8), (128, 0, 8), (1, 0, 1),
                             (0, 0, 1), (0x7FFFFFFFFFFFFFFF, 0, 64),
                             (1 << 62, 0, 64), (0xF0, 4, 4), (0x70, 4, 4),
                             (1 << 61, 0, 62), ((1 << 62) - 1, 0, 62),
                             (M64, 0, 64), (1 << 63, 0, 64),
                             (1 << 62, 0, 63), ((1 << 63) - 1, 0, 63)):
        cases.append((f"bitfield_get_signed({word}, {off}, {width})",
                      _bf_get_signed(word, off, width)))
    for word, off, width, value in ((0, 0, 8, -1), (0, 0, 8, -128), (0, 0, 8, 127),
                                    (0, 0, 1, -1), (0, 0, 1, 0), (255, 4, 4, -8),
                                    (255, 4, 4, 7),
                                    (0, 0, 64, "(-9223372036854775807 - 1)"),
                                    (0, 0, 64, 9223372036854775807),
                                    (0, 0, 64, 0), (255, 0, 64, 0),
                                    (0, 0, 8, 0)):
        py_value = (-9223372036854775807 - 1) if isinstance(value, str) else value
        cases.append((f"bitfield_set_signed({word}, {off}, {width}, {value})",
                      _bf_set_signed(word, off, width, py_value)))
    return cases


# Each probe must panic (exit 101) in the baseline: one bounds check each.
_RANGE = "bitfield range out of bounds"
_VALUE = "bitfield value out of range"
PANIC_PROBES = [
    ("bitfield_get(0, -1, 4)", _RANGE),        # offset < 0
    ("bitfield_get(0, 0, 0)", _RANGE),         # width < 1
    ("bitfield_get(0, 0, 65)", _RANGE),        # width > 64
    ("bitfield_get(0, 60, 8)", _RANGE),        # offset + width > 64
    ("bitfield_set(0, 0, 4, 16)", _VALUE),     # value > mask
    ("bitfield_set(0, -1, 4, 1)", _RANGE),     # offset < 0 (set)
    ("bitfield_set_signed(0, 0, 8, 128)", _VALUE),    # value >= limit
    ("bitfield_set_signed(0, 0, 8, -129)", _VALUE),   # value < -limit
    ("bitfield_set_signed(0, 0, 0, 0)", _RANGE),      # width < 1
    ("bitfield_set_signed(0, 0, 65, 0)", _RANGE),     # width > 64
    ("bitfield_set(0, 0, 0, 0)", _RANGE),       # width < 1 (set)
    ("bitfield_set(0, 0, 65, 0)", _RANGE),      # width > 64 (set)
    ("bitfield_set(0, 60, 8, 1)", _RANGE),      # offset + width > 64 (set)
    ("bitfield_set_signed(0, -1, 8, 1)", _RANGE),  # offset < 0 via set
    ("bitfield_get(0, 57, 8)", _RANGE),    # offset + width == 65 exactly
    ("bitfield_set(0, 57, 8, 1)", _RANGE),  # offset + width == 65 (set)
]


def oracle_source(target_name):
    lines = [f'import "{target_name}";']
    lines += [f"print({expr});" for expr, _ in oracle_cases()]
    lines.append("print(424242);")
    return "\n".join(lines) + "\n"


def expected_stdout():
    return "".join(f"{value}\n" for _, value in oracle_cases()) + "424242\n"


def probe_source(target_name, expr):
    return (f'import "{target_name}";\nprint(555);\nprint({expr});\nprint(556);\n')


# ------------------------------------------------------------ mutant sites

_MULTI_OPS = [("<<", "shift_swap", ">>"), (">>", "shift_swap", "<<"),
              ("<=", "compare_flip", "<"), (">=", "compare_flip", ">"),
              ("==", "compare_flip", "!="), ("!=", "compare_flip", "=="),
              ("&&", "logical_swap", "||"), ("||", "logical_swap", "&&")]
_SINGLE_OPS = {"+": ("arith_swap", "-"), "-": ("arith_swap", "+"),
               "*": ("arith_swap", "/"), "/": ("arith_swap", "*"),
               "%": ("arith_swap", "*"), "<": ("compare_flip", "<="),
               ">": ("compare_flip", ">="), "&": ("bitwise_swap", "|"),
               "|": ("bitwise_swap", "&"), "^": ("bitwise_swap", "&")}


def find_sites(source):
    """Return (sites, excluded_huge_constants). Site: dict with start/end
    offsets, operator kind, original text, replacement text, line number."""
    sites, excluded = [], 0
    i, n = 0, len(source)
    while i < n:
        ch = source[i]
        if source.startswith("//", i):
            j = source.find("\n", i)
            i = n if j < 0 else j
            continue
        if source.startswith("/*", i):
            j = source.find("*/", i + 2)
            i = n if j < 0 else j + 2
            continue
        if ch == '"':
            j = i + 1
            while j < n and source[j] != '"':
                j += 2 if source[j] == "\\" else 1
            i = j + 1
            continue
        if ch == "'":
            j = i + 1
            while j < n and source[j] != "'":
                j += 2 if source[j] == "\\" else 1
            i = j + 1
            continue
        matched = False
        for text, kind, repl in _MULTI_OPS:
            if source.startswith(text, i):
                sites.append({"start": i, "end": i + len(text), "kind": kind,
                              "original": text, "replacement": repl})
                i += len(text)
                matched = True
                break
        if matched:
            continue
        if ch.isdigit() and (i == 0 or not (source[i - 1].isalnum() or source[i - 1] == "_")):
            m = re.match(r"0[xX][0-9a-fA-F]+|\d+", source[i:])
            text = m.group(0)
            value = int(text, 16) if text.lower().startswith("0x") else int(text)
            if value > 10**18:
                excluded += 1
            else:
                sites.append({"start": i, "end": i + len(text),
                              "kind": "constant_plus1", "original": text,
                              "replacement": str(value + 1)})
            i += len(text)
            continue
        if ch in _SINGLE_OPS:
            kind, repl = _SINGLE_OPS[ch]
            sites.append({"start": i, "end": i + 1, "kind": kind,
                          "original": ch, "replacement": repl})
            i += 1
            continue
        i += 1
    # panic_drop sites: whole panic("..."); statements
    for m in re.finditer(r'panic\("[^"]*"\);', source):
        sites.append({"start": m.start(), "end": m.end(), "kind": "panic_drop",
                      "original": m.group(0), "replacement": ""})
    for s in sites:
        s["line"] = source.count("\n", 0, s["start"]) + 1
        line_start = source.rfind("\n", 0, s["start"]) + 1
        line_end = source.find("\n", s["start"])
        s["context"] = source[line_start:line_end if line_end >= 0 else n].strip()
        s["column"] = s["start"] - line_start + 1
    sites.sort(key=lambda s: (s["start"], s["kind"]))
    return sites, excluded


def select_sites(sites, count, seed):
    """Deterministic stratified selection: shuffle within each operator
    kind with the seed, then round-robin across kinds."""
    by_kind = collections.defaultdict(list)
    for s in sites:
        by_kind[s["kind"]].append(s)
    rng = random.Random(seed)
    for kind in sorted(by_kind):
        rng.shuffle(by_kind[kind])
    kinds = sorted(by_kind)
    selected, idx = [], 0
    while len(selected) < min(count, len(sites)):
        progressed = False
        for kind in kinds:
            if idx < len(by_kind[kind]) and len(selected) < count:
                selected.append(by_kind[kind][idx])
                progressed = True
        if not progressed:
            break
        idx += 1
    return selected


def apply_mutant(source, site):
    return source[:site["start"]] + site["replacement"] + source[site["end"]:]


# ------------------------------------------------------------ execution

def _compile_run(tree, compiler, opt, workdir, target_name, target_source,
                 program_source, compile_timeout=30, run_timeout=10):
    """Write target copy + program into workdir, compile, run.
    Returns (status, rc, stdout, stderr_tail); status in
    ran/compile_error/timeout/spawn_error."""
    workdir = Path(workdir)
    (workdir / target_name).write_text(target_source)
    prog = workdir / "oracle.nx"
    prog.write_text(program_source)
    binary = workdir / "oracle_bin"
    if binary.exists():
        binary.unlink()  # driver refuses to overwrite an existing output
    try:
        p = subprocess.run([str(Path(tree) / compiler), "build", str(prog), opt,
                            "-o", str(binary)], cwd=tree, timeout=compile_timeout,
                           stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    except subprocess.TimeoutExpired:
        return "timeout", None, "", "compile timeout"
    except OSError as e:
        return "spawn_error", None, "", str(e)
    if p.returncode != 0:
        return ("compile_error", p.returncode, "",
                p.stderr.decode("utf-8", "replace")[-400:])
    try:
        p = subprocess.run([str(binary)], cwd=tree, timeout=run_timeout,
                           stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    except subprocess.TimeoutExpired as e:
        return ("timeout", None, (e.stdout or b"").decode("utf-8", "replace"),
                "run timeout")
    except OSError as e:
        return "spawn_error", None, "", str(e)
    return ("ran", p.returncode, p.stdout.decode("utf-8", "replace"),
            p.stderr.decode("utf-8", "replace")[-400:])


def _first_diff_line(expected, got):
    e, g = expected.splitlines(), got.splitlines()
    for i in range(max(len(e), len(g))):
        ev = e[i] if i < len(e) else "<missing>"
        gv = g[i] if i < len(g) else "<missing>"
        if ev != gv:
            return {"line": i, "expected": ev, "got": gv}
    return None


def run_gate(tree=ROOT, target="std/bit.nx", count=40, seed=20261228,
             compiler="nxc-self", opt="-O2", jobs=4, out_dir=None,
             progress=False):
    tree = Path(tree)
    target_path = tree / target
    t0 = time.time()
    if not target_path.is_file():
        return {"tool": "tools/mutation_gate.py", "error": f"target {target} not found"}
    if not (tree / compiler).is_file():
        return {"tool": "tools/mutation_gate.py",
                "error": f"compiler {compiler} not found in tree"}
    source = target_path.read_text()
    target_name = target_path.name
    sites, excluded = find_sites(source)
    selected = select_sites(sites, count, seed)

    # Baseline: oracle must match the independent Python model exactly,
    # and every panic probe must panic with exit 101.
    with tempfile.TemporaryDirectory(prefix="mutation_baseline_") as d:
        status, rc, stdout, err = _compile_run(
            tree, compiler, opt, d, target_name, source, oracle_source(target_name))
    baseline = {"status": status, "rc": rc,
                "oracle_cases": len(oracle_cases()),
                "matches_python_model": status == "ran" and rc == 0
                and stdout == expected_stdout()}
    if not baseline["matches_python_model"]:
        return {"tool": "tools/mutation_gate.py", "target": target,
                "error": "baseline oracle does not match Python model; "
                         "mutant results would be meaningless",
                "baseline": baseline,
                "first_diff": _first_diff_line(expected_stdout(), stdout),
                "stderr_tail": err}
    probe_baseline = []
    for expr, message in PANIC_PROBES:
        with tempfile.TemporaryDirectory(prefix="mutation_probe_") as d:
            status, rc, stdout, err = _compile_run(
                tree, compiler, opt, d, target_name, source,
                probe_source(target_name, expr))
        probe_baseline.append({"expr": expr, "status": status, "rc": rc,
                               "stdout": stdout,
                               "panic_message_seen": message in err})
    bad_probes = [p for p in probe_baseline
                  if not (p["status"] == "ran" and p["rc"] == 101
                          and p["stdout"] == "555\n"
                          and p["panic_message_seen"])]
    if bad_probes:
        return {"tool": "tools/mutation_gate.py", "target": target,
                "error": "baseline panic probe(s) did not panic with exit 101",
                "baseline": baseline, "bad_probes": bad_probes}

    def work(mutant_index):
        site = selected[mutant_index]
        mutated = apply_mutant(source, site)
        with tempfile.TemporaryDirectory(prefix=f"mutation_{mutant_index}_") as d:
            status, rc, stdout, err = _compile_run(
                tree, compiler, opt, d, target_name, mutated,
                oracle_source(target_name))
            if status == "compile_error":
                verdict, detail = "stillborn_compile_error", {"stderr_tail": err}
            elif status != "ran":
                verdict, detail = "killed_" + status, {"stderr_tail": err}
            elif rc != 0 or stdout != expected_stdout():
                verdict = "killed"
                detail = {"rc": rc,
                          "first_diff": _first_diff_line(expected_stdout(), stdout)}
            else:
                verdict, detail = "survived", {}
                for expr, message in PANIC_PROBES:
                    pstatus, prc, pstdout, perr = _compile_run(
                        tree, compiler, opt, d, target_name, mutated,
                        probe_source(target_name, expr))
                    if not (pstatus == "ran" and prc == 101
                            and pstdout == "555\n" and message in perr):
                        verdict = "killed"
                        detail = {"killed_by_panic_probe": expr,
                                  "probe_status": pstatus, "probe_rc": prc,
                                  "probe_stdout": pstdout[:200]}
                        break
        record = {"mutant": mutant_index, "kind": site["kind"],
                  "line": site["line"], "column": site["column"],
                  "original": site["original"],
                  "replacement": site["replacement"],
                  "context": site["context"], "verdict": verdict,
                  "detail": detail}
        if verdict == "survived":
            key = (site["kind"], site["line"], site["column"])
            if key in KNOWN_EQUIVALENT:
                record["triage"] = "equivalent"
                record["triage_reason"] = KNOWN_EQUIVALENT[key]
            else:
                record["triage"] = "uncovered"
                record["triage_reason"] = (
                    "oracle trace + panic probes did not distinguish this "
                    "mutant; equivalence is not proven -- either the oracle "
                    "lacks a distinguishing case or the mutant is equivalent")
            if out_dir:
                out = Path(out_dir)
                out.mkdir(parents=True, exist_ok=True)
                (out / f"survivor_{mutant_index}_{site['kind']}_line{site['line']}.nx"
                 ).write_text(mutated)
        if progress:
            print(f"mutation_gate: mutant {mutant_index + 1}/{len(selected)} "
                  f"{site['kind']} line {site['line']} -> {verdict}",
                  file=sys.stderr)
        return record

    with ThreadPoolExecutor(max_workers=max(1, jobs)) as ex:
        records = list(ex.map(work, range(len(selected))))

    verdicts = collections.Counter(r["verdict"] for r in records)
    killed = verdicts.get("killed", 0) + sum(
        v for k, v in verdicts.items() if k.startswith("killed_"))
    survived = verdicts.get("survived", 0)
    stillborn = verdicts.get("stillborn_compile_error", 0)
    by_kind = {}
    for kind in sorted({r["kind"] for r in records}):
        sub = [r for r in records if r["kind"] == kind]
        by_kind[kind] = dict(collections.Counter(r["verdict"] for r in sub))
    summary = {
        "tool": "tools/mutation_gate.py",
        "target": target,
        "target_lines": source.count("\n") + 1,
        "compiler": compiler, "opt": opt, "seed": seed,
        "baseline": baseline,
        "panic_probes": len(PANIC_PROBES),
        "sites_total": len(sites),
        "sites_by_kind": dict(sorted(collections.Counter(
            s["kind"] for s in sites).items())),
        "excluded_huge_constant_sites": excluded,
        "mutants_run": len(records),
        "killed": killed, "survived": survived, "stillborn": stillborn,
        "verdicts": dict(sorted(verdicts.items())),
        "kill_rate_valid_mutants": (killed / (killed + survived)
                                    if killed + survived else None),
        "kill_rate_incl_stillborn_as_killed": (
            (killed + stillborn) / len(records) if records else None),
        "survived_equivalent": sum(
            1 for r in records if r["verdict"] == "survived"
            and r.get("triage") == "equivalent"),
        "survived_uncovered": sum(
            1 for r in records if r["verdict"] == "survived"
            and r.get("triage") == "uncovered"),
        "kill_rate_excl_equivalent_survivors": (
            killed / (killed + sum(
                1 for r in records if r["verdict"] == "survived"
                and r.get("triage") == "uncovered"))
            if killed else None),
        "by_kind": by_kind,
        "survivors": [r for r in records if r["verdict"] == "survived"],
        "records": records,
        "wall_s": round(time.time() - t0, 2),
        "excluded_known_bug_cases": [],
        "note": "target mutated only in temporary copies; tree file untouched",
    }
    if out_dir:
        out = Path(out_dir)
        out.mkdir(parents=True, exist_ok=True)
        (out / "summary.json").write_text(json.dumps(summary, indent=1))
    return summary


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--count", type=int, default=40)
    ap.add_argument("--seed", type=int, default=20261228)
    ap.add_argument("--target", default="std/bit.nx")
    ap.add_argument("--compiler", default="nxc-self")
    ap.add_argument("--opt", default="-O2")
    ap.add_argument("--jobs", type=int, default=4)
    ap.add_argument("--tree", default=str(ROOT))
    ap.add_argument("--out", default=None,
                    help="directory to save survivor mutants + summary.json")
    a = ap.parse_args(argv)
    summary = run_gate(tree=a.tree, target=a.target, count=a.count, seed=a.seed,
                       compiler=a.compiler, opt=a.opt, jobs=a.jobs,
                       out_dir=a.out, progress=True)
    print(json.dumps(summary, indent=1))
    return 2 if "error" in summary else 0


if __name__ == "__main__":
    sys.exit(main())
