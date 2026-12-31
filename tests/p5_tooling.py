#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Tranche D tooling/verification (tools/tooling/audit.py).

Pure-Python checks plus a small seeded differential run on the C
seed (nixc -O0 vs -O2, which needs no LLVM). The frontend driver
(nxc-self) is exercised only when it can actually run; otherwise
that part is labelled skipped, never counted as passed.
"""
import datetime
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
from tooling import audit  # noqa: E402

checks = 0
failures = []
skips = []


def check(name, ok, detail=""):
    global checks
    checks += 1
    if not ok:
        failures.append(f"{name}: {detail}")


def codes(findings):
    return [f["code"] for f in findings]


def write(tmp, name, text):
    p = Path(tmp) / name
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(text)
    return str(p)


def main():
    today = datetime.date(2026, 12, 25)
    with tempfile.TemporaryDirectory() as tmp:
        # 4.23 TODO/stub gate with expiry
        f = write(tmp, "a.nx", "// TODO: later\nprint(1);\n")
        check("todo unannotated", codes(audit.check_todo([f], today))
              == ["A2301"])
        f = write(tmp, "b.nx",
                  "// TODO(qwert, expires=2027-06-01): wire it\n")
        got = audit.check_todo([f], today)
        check("todo live is info", codes(got) == ["A2304"]
              and got[0]["severity"] == "info", str(got))
        f = write(tmp, "c.nx",
                  "// FIXME(qwert, expires=2026-01-01): old\n")
        check("todo expired", codes(audit.check_todo([f], today))
              == ["A2303"])
        f = write(tmp, "d.nx", 'panic("not implemented");\n')
        check("panic stub", codes(audit.check_todo([f], today))
              == ["A2305"])
        check("tree todo-clean",
              audit.check_todo([str(ROOT / "bootstrap"),
                                str(ROOT / "std" / "nx")], today) == [])

        # 4.22 constant-time labelling
        f = write(tmp, "ct1.nx",
                  "// constant-time compare\n"
                  "function ct_equal(a:String,b:String):bool "
                  "{return a==b;}\n")
        check("ct unqualified", "A2201" in codes(audit.check_ct([f])))
        f = write(tmp, "ct2.nx",
                  "// source-level only; lengths are public\n"
                  "function ct_equal(a:String,b:String):bool "
                  "{return true;}\n")
        check("ct qualified", audit.check_ct([f]) == [])
        f = write(tmp, "ct3.nx",
                  "if given_token == stored_token {print(1);}\n")
        check("secret ==", codes(audit.check_ct([f])) == ["A2203"])
        tree_ct = audit.check_ct([str(ROOT / "std" / "nx")])
        check("tree ct findings fixed at integration (0)",
              tree_ct == [], str(tree_ct))

        # 4.7 migration hints (no main() implemented)
        f = write(tmp, "m.nx",
                  "fn main() { println!(\"hi\"); }\n"
                  "fn add(a: i32) -> i32 { a }\n"
                  "let mut x = 1;\n"
                  "func main() {}\n"
                  "y := 2\n"
                  "package main\n"
                  "int main() { return 0; }\n")
        got = codes(audit.check_migrate([f]))
        for want in ("A0701", "A0702", "A0704", "A0705", "A0706",
                     "A0707", "A0708", "A0709", "A0711"):
            check(f"migrate {want}", want in got, str(got))
        check("migrate clean on ct.nx",
              audit.check_migrate([str(ROOT / "std/nx/ct.nx")]) == [])

        # 4.17 autofix: fn->function (never main), x==true -> x
        new, n = audit.apply_fixes(
            "fn add(a:int):int {return a;}\n"
            "fn main() {}\nif ready == true {print(1);}\n")
        check("autofix count", n == 2, new)
        check("autofix fn", "function add" in new, new)
        check("autofix keeps fn main", "fn main" in new, new)
        check("autofix bool", "if ready {" in new, new)
        reg = audit.lint_code_registry()
        check("lint gaps", reg["gaps"] == ["L002", "L004"], str(reg))
        check("lint codes found", len(reg["codes"]) == 26, str(reg))
        check("audit codes found", len(reg["audit_codes"]) == 39)

        # 4.20 transitive capability denial
        f = write(tmp, "app.nx",
                  'import "std/nx/socket.nx";\nprint(1);\n')
        found, report = audit.check_caps([f], deny=["net"])
        check("deny net transitive",
              codes(found) == ["A2001"], str(found))
        caps = report[f]["capabilities"]
        check("caps include net+ffi", "net" in caps and "ffi" in caps,
              str(caps))
        found, _ = audit.check_caps([f], deny=["process"])
        check("allow absent cap", found == [], str(found))
        try:
            audit.check_caps([f], deny=["bogus"])
            check("unknown cap fails closed", False)
        except audit.FailClosed:
            check("unknown cap fails closed", True)
        f = write(tmp, "pure.nx", "print(1+2);\n")
        found, report = audit.check_caps([f], deny=list(audit.CAPS))
        check("pure program no caps", found == []
              and report[f]["capabilities"] == {}, str(report))

        # 4.21 frozen/offline hygiene
        check("pkg example clean", audit.check_pkg(
            [str(ROOT / "examples/packages30/app"),
             str(ROOT / "examples/modules31")]) == [])
        proj = Path(tmp) / "proj"
        write(tmp, "proj/nix.toml",
              '[package]\nname="x"\nversion="0.1.0"\n'
              '[dependencies]\nmath="^1.0.0"\n')
        got = codes(audit.check_pkg([str(proj)]))
        check("pkg floating+unlocked",
              "A2103" in got and "A2105" in got, str(got))
        write(tmp, "proj/nix.lock", json.dumps(
            {"root": "other", "locked_by": "0.122.0",
             "packages": {}}))
        got = codes(audit.check_pkg([str(proj)]))
        check("pkg stale lock", "A2107" in got and "A2109" in got,
              str(got))

        # 4.3 fail-closed gate + 4.8 kill switches
        f = write(tmp, "g.nx", "print(1);\n")
        report = audit.run_gate([f], ["todo", "ct"], set())
        check("gate clean", report["ok"] and report["ran"]
              == ["todo", "ct"], str(report))
        for name, fn in (
                ("gate empty checks",
                 lambda: audit.run_gate([f], [], set())),
                ("gate unknown check",
                 lambda: audit.run_gate([f], ["bogus"], set())),
                ("gate missing path",
                 lambda: audit.run_gate(["/no/such.nx"], ["todo"],
                                        set())),
                ("unknown kill switch",
                 lambda: audit.disabled_checks(["bogus"]))):
            try:
                fn()
                check(name, False)
            except audit.FailClosed:
                check(name, True)
        f = write(tmp, "g2.nx", "// TODO: x\n")
        report = audit.run_gate([f], ["todo"], {"todo"})
        check("kill switch visible", report["ok"]
              and report["disabled"] == ["todo"]
              and report["ran"] == [], str(report))
        os.environ["NIX_AUDIT_DISABLE"] = "ct"
        try:
            check("env kill switch",
                  audit.disabled_checks([]) == {"ct"})
        finally:
            del os.environ["NIX_AUDIT_DISABLE"]

        # 4.8 stats
        stats = audit.source_stats([str(ROOT / "std/nx/ct.nx")])
        check("stats totals", stats["totals"]["files"] == 1
              and stats["totals"]["functions"] >= 6, str(stats))

        # 4.10 semantics citation coverage
        sem = audit.semantics_report()
        check("semantics defined", sem["defined"] == 54, str(sem))
        check("semantics cited", sem["cited"] == 31, str(sem))
        check("semantics no orphans", sem["orphans"] == [], str(sem))
        check("semantics uncovered listed",
              len(sem["uncovered"]) == 23, str(sem["uncovered"]))

        # 4.9 seeded differential fuzz: deterministic corpus, then
        # a real seed-vs-seed (-O0/-O2) run when nixc runs here.
        a = audit.fuzz(seed=7, count=5, dry_run=True)
        b = audit.fuzz(seed=7, count=5, dry_run=True)
        check("fuzz corpus deterministic",
              a["corpus_sha256"] == b["corpus_sha256"], str(a))
        seed = ROOT / "nixc"
        probe = subprocess.run([str(seed)], capture_output=True,
                               text=True)
        if seed.exists() and "usage:" in probe.stdout + probe.stderr:
            report = audit.fuzz(seed=7, count=6,
                                left=(str(seed), ["-O0"]),
                                right=(str(seed), ["-O2"]))
            check("fuzz seed O0 vs O2", report["mismatches"] == [],
                  str(report["mismatches"][:1]))
        else:
            skips.append("nixc seed not runnable; fuzz run skipped")
        frontend = ROOT / "nxc-self"
        probe = subprocess.run([str(frontend), "--help"],
                               capture_output=True, text=True)
        if probe.returncode == 0 or "usage" in (
                probe.stdout + probe.stderr).lower():
            report = audit.fuzz(seed=7, count=4,
                                left=(str(seed), ["-O2"]),
                                right=(str(frontend), ["-O2"]))
            check("fuzz seed vs frontend",
                  report["mismatches"] == [],
                  str(report["mismatches"][:1]))
        else:
            skips.append("nxc-self not runnable here "
                         f"(rc={probe.returncode}); frontend "
                         "differential skipped, not passed")

        # CLI surface: exit codes are the gate contract
        cli = [sys.executable, str(ROOT / "tools/tooling/audit.py")]
        r = subprocess.run(cli + ["gate", "--checks", "todo,ct",
                                  str(ROOT / "std/nx/ct.nx")],
                           capture_output=True, text=True, cwd=ROOT)
        check("cli gate clean rc0", r.returncode == 0, r.stderr)
        r = subprocess.run(cli + ["gate", "/no/such.nx"],
                           capture_output=True, text=True, cwd=ROOT)
        check("cli fail-closed rc2", r.returncode == 2
              and "FAIL-CLOSED" in r.stderr, r.stderr)
        r = subprocess.run(cli + ["caps", "--deny-cap", "net",
                                  str(ROOT / "examples/tooling.nx")],
                           capture_output=True, text=True, cwd=ROOT)
        check("cli caps rc0", r.returncode == 0, r.stderr)

    for s in skips:
        print(f"SKIP (labelled): {s}")
    if failures:
        print(f"p5_tooling: {len(failures)} failures of {checks}")
        for f in failures:
            print("FAIL", f)
        return 1
    print(f"p5_tooling: {checks} checks passed, "
          f"{len(skips)} labelled skips")
    return 0


if __name__ == "__main__":
    sys.exit(main())
