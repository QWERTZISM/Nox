#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Item 12 child C: cross-backend differential fuzzing + mutation gate.

Runs tools/diff_fuzz.py at a modest count (80 generated programs x the
default 4 configurations: self-hosted frontend -O0/-O2 on LLVM 19.1.1,
self-hosted -O2 on LLVM 17 via NIX_LLVM_LIB, C seed frontend -O2) and
tools/mutation_gate.py (32 stratified source mutants of std/bit.nx,
mutated only in temporary copies) and asserts:
  * 0 differential mismatches (stdout + exit code, exactly) and
    0 generator-invalid programs;
  * mutation baseline oracle matches the independent Python model,
    kill rate is reported and >= 0.85, and every survivor is triaged
    (equivalent with justification, or uncovered);
  * the mutation target file in the tree is byte-identical afterwards.

Scale gates are NOT met by this test and are not claimed: it prints the
exact fractions (80/100000 differential, 80/1000000 fuzz inputs if
credited, 0/50000 interpreter -- no interpreter configuration here).
Kept reasonably fast (< ~3 min): larger campaigns run via the tools' CLIs.
"""
import hashlib
import importlib.util
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def load_tool(name):
    spec = importlib.util.spec_from_file_location(name, ROOT / "tools" / f"{name}.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


diff_fuzz = load_tool("diff_fuzz")
mutation_gate = load_tool("mutation_gate")

# --- generator determinism / soundness surface ---
p1 = diff_fuzz.generate_program(20261228, 7)
p2 = diff_fuzz.generate_program(20261228, 7)
p3 = diff_fuzz.generate_program(20261228, 8)
assert p1 == p2, "generator not deterministic for same (seed, index)"
assert p1 != p3, "generator ignores index"
for banned in ("import ", "random", "time", "argv", "env"):
    assert banned not in p1, f"generated program mentions {banned!r}: {p1}"

# --- differential campaign ---
diff = diff_fuzz.run_campaign(tree=ROOT, seed=20261228, count=80,
                              configs=diff_fuzz.DEFAULT_CONFIGS, jobs=4)
assert "error" not in diff, diff.get("error")
unavailable = {k: v["reason"] for k, v in diff["config_availability"].items()
               if not v["available"]}
assert not unavailable, f"expected all default configs available: {unavailable}"
assert diff["programs"] == 80 and diff["builds"] == 80 * 4, diff
assert diff["generator_invalid_count"] == 0, diff["generator_invalid"]
assert diff["mismatch_count"] == 0, diff["mismatches"]
gates = diff["scale_gates"]
assert gates["differential"]["fraction_of_gate"] == 80 / 100_000
assert gates["fuzz"]["fraction_of_gate"] == 80 / 1_000_000
assert gates["interpreter"]["this_campaign_programs"] == 0
assert not any(g["gate_met_by_this_campaign"] for g in gates.values())
print(f"diff_fuzz: {diff['programs']} programs x {len(diff['configs_run'])} configs "
      f"({', '.join(diff['configs_run'])}) = {diff['builds']} builds, "
      f"{diff['runs']} runs, mismatches=0, generator_invalid=0, "
      f"panic_exit101={diff['panic_exit101_programs']}, "
      f"exit_histogram={diff['exit_code_histogram_first_config']}, "
      f"wall={diff['wall_s']}s")
print(f"scale fractions (gates NOT met): differential "
      f"80/100000={gates['differential']['fraction_of_gate']:.4%}, fuzz "
      f"80/1000000={gates['fuzz']['fraction_of_gate']:.4%} if credited, "
      f"interpreter 0/50000=0%")

# --- mutation gate ---
target = ROOT / "std" / "bit.nx"
before = hashlib.sha256(target.read_bytes()).hexdigest()
mut = mutation_gate.run_gate(tree=ROOT, target="std/bit.nx", count=32,
                             seed=20261228, jobs=4)
after = hashlib.sha256(target.read_bytes()).hexdigest()
assert before == after, "mutation gate modified the tree target in place"
assert "error" not in mut, mut.get("error")
assert mut["baseline"]["matches_python_model"], mut["baseline"]
assert mut["mutants_run"] == 32, mut["mutants_run"]
assert mut["killed"] + mut["survived"] + mut["stillborn"] == 32, mut["verdicts"]
assert mut["kill_rate_valid_mutants"] is not None
assert mut["kill_rate_valid_mutants"] >= 0.85, (
    f"kill rate {mut['kill_rate_valid_mutants']:.3f} below 0.85; "
    f"survivors={mut['survivors']}")
for survivor in mut["survivors"]:
    assert survivor["triage"] in ("equivalent", "uncovered"), survivor
    assert survivor["triage_reason"], survivor
print(f"mutation_gate: target=std/bit.nx sites={mut['sites_total']} "
      f"{mut['sites_by_kind']}, mutants={mut['mutants_run']}, "
      f"killed={mut['killed']}, survived={mut['survived']}, "
      f"stillborn={mut['stillborn']}, "
      f"kill_rate_valid={mut['kill_rate_valid_mutants']:.4f}, "
      f"oracle_cases={mut['baseline']['oracle_cases']}, "
      f"panic_probes={mut['panic_probes']}, wall={mut['wall_s']}s")
for survivor in mut["survivors"]:
    print(f"  survivor triaged {survivor['triage']}: {survivor['kind']} "
          f"line {survivor['line']} {survivor['original']!r} -> "
          f"{survivor['replacement']!r} | {survivor['context']}")

print("item12_diff_mutation PASS")
