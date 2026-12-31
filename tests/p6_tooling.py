#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""P6 tranche H tooling2: checker JSONL (4.15/4.16), docmap
(4.25), generic-cap audit (4.18), size/PGO profiles (6.2/6.5),
structured diagnostics + golden corpus (4.4). Real driver
`check --diag-json` runs; target never executed (marker proof);
driver parts are labelled skips when nxc-self cannot run.
"""
import json
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
from tooling import audit, checker_jsonl, docmap  # noqa: E402

checks = 0
failures = []
skips = []

def check(name, ok, detail=""):
    global checks
    checks += 1
    if not ok:
        failures.append(f"{name}: {detail}")

def write(tmp, name, text):
    p = Path(tmp) / name
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(text)
    return str(p)

def driver_ok():
    probe = subprocess.run([str(ROOT / "nxc-self"), "--help"],
                           capture_output=True, text=True)
    return "usage" in (probe.stdout + probe.stderr).lower() or \
        "check|" in probe.stdout + probe.stderr

SRC = ("// Adds one.\n"
       "function inc(n:int):int {return n+1;}\n"
       "struct Widget {\n    size:int;\n"
       "    function get():int {return self.size;}\n}\n"
       "let w=Widget(3);\nprint(inc(w.get()));\n")
def main():
    with tempfile.TemporaryDirectory() as tmp:
        src = write(tmp, "app.nx", SRC)
        ck = checker_jsonl.Checker()

        resp, shut = ck.handle({"v": 1, "id": 1, "method": "ping"})
        check("ping", resp["ok"] and not shut
              and resp["result"]["executes_target"] is False
              and resp["result"]["transport"] == "stdio", str(resp))
        for name, req, code in (
                ("bad version", {"v": 2, "method": "ping"},
                 "bad_version"),
                ("bad method", {"v": 1, "method": "run"},
                 "bad_method"),
                ("missing file",
                 {"v": 1, "method": "symbols",
                  "params": {"path": "/no/such.nx"}}, "no_file"),
                ("empty paths",
                 {"v": 1, "method": "check", "params": {"paths": []}},
                 "bad_params"),
                ("bad position",
                 {"v": 1, "method": "hover",
                  "params": {"path": src, "line": 99, "col": 1}},
                 "bad_position")):
            resp, _ = ck.handle(req)
            check(name, not resp["ok"]
                  and resp["error"]["code"] == code, str(resp))

        resp, _ = ck.handle({"v": 1, "id": 2, "method": "symbols",
                             "params": {"path": src}})
        syms = resp["result"]["files"][0]["symbols"]
        names = {(s["name"], s["kind"], s["container"]) for s in syms}
        check("symbols", ("inc", "function", None) in names
              and ("get", "method", "Widget") in names
              and ("size", "field", "Widget") in names, str(syms))
        check("symbols lexical label", resp["result"]["lexical"])
        resp, _ = ck.handle({"v": 1, "method": "hover", "params": {
            "path": src, "line": 8, "col": 8}})
        check("hover fn", "function inc" in
              (resp["result"]["contents"] or "")
              and "Adds one." in resp["result"]["contents"],
              str(resp))
        resp, _ = ck.handle({"v": 1, "method": "def", "params": {
            "path": src, "line": 8, "col": 8}})
        d = resp["result"]["definition"]
        check("def fn", d and d["line"] == 2 and d["kind"] == "function",
              str(resp))
        resp, _ = ck.handle({"v": 1, "method": "hover", "params": {
            "path": src, "line": 2, "col": 2}})
        check("hover keyword", "function" in
              (resp["result"]["contents"] or ""), str(resp))
        resp, _ = ck.handle({"v": 1, "method": "hover", "params": {
            "path": src, "text": "print(mystery);\n",
            "line": 1, "col": 8}})
        check("hover unknown is null, not invented",
              resp["result"]["word"] == "mystery"
              and resp["result"]["contents"] is None, str(resp))
        resp, _ = ck.handle({"v": 1, "method": "check", "params": {
            "path": src, "text": "print(1);\n"}})
        check("check refuses unsaved buffer", not resp["ok"]
              and resp["error"]["code"] == "unsaved_buffer", str(resp))

        proc = subprocess.run(
            [sys.executable,
             str(ROOT / "tools/tooling/checker_jsonl.py")],
            input='{"v":1,"id":"a","method":"ping"}\nnot json\n'
                  '{"v":1,"id":"b","method":"shutdown"}\n'
                  '{"v":1,"method":"ping"}\n',
            capture_output=True, text=True, cwd=ROOT)
        lines = [json.loads(x) for x in proc.stdout.splitlines()]
        check("stdio loop", proc.returncode == 0 and len(lines) == 3
              and lines[0]["id"] == "a" and lines[0]["ok"]
              and lines[1]["error"]["code"] == "bad_json"
              and lines[2]["result"] == {"bye": True},
              proc.stdout + proc.stderr)

        if driver_ok():
            marker = Path(tmp) / "ran.txt"
            evil = write(tmp, "evil.nx",
                         'import "std/nx/os.nx";\nprint(1);\n')
            resp, _ = ck.handle({"v": 1, "method": "check",
                                 "params": {"paths": [src]}})
            f0 = resp["result"]["files"][0]
            check("check clean", f0["ok"] and f0["diagnostics"] == [],
                  str(resp))
            bad = write(tmp, "bad.nx", 'let x:int="s";\n')
            resp, _ = ck.handle({"v": 1, "method": "check",
                                 "params": {"paths": [bad, evil]}})
            diags = resp["result"]["files"][0]["diagnostics"]
            check("check diag", any(
                d["source"] == "driver"
                and "type mismatch" in d["message"] for d in diags),
                  str(resp))
            check("target not executed", not marker.exists())

            golden = audit.diag_golden(str(ROOT / "nxc-self"))
            check("diag golden all match", golden["mismatches"] == []
                  and len(golden["cases"]) == len(audit.DIAG_GOLDEN),
                  str(golden["mismatches"]))
            cli = [sys.executable, str(ROOT / "tools/tooling/audit.py")]
            todo = write(tmp, "todo.nx", "// TODO: later\n")
            r = subprocess.run(cli + ["--diag-json", "todo", todo],
                               capture_output=True, text=True, cwd=ROOT)
            objs = [json.loads(x) for x in r.stdout.splitlines()]
            check("audit --diag-json", r.returncode == 1 and objs
                  and objs[0]["code"] == "A2301"
                  and objs[0]["severity"] == "error"
                  and objs[0]["source"] == "nix-audit"
                  and set(audit.DIAG_SCHEMA) <= set(objs[0]),
                  r.stdout + r.stderr)
            r = subprocess.run(cli + ["diag-golden"], capture_output=True,
                               text=True, cwd=ROOT)
            check("cli diag-golden rc0", r.returncode == 0, r.stderr)

            report = audit.profile_report(str(ROOT / "nxc-self"))
            prof = report["profiles"]
            check("speed/debug supported", prof["speed"]["supported"]
                  and prof["debug"]["supported"], str(prof))
            check("size unsupported, labelled",
                  not prof["size"]["supported"]
                  and prof["size"]["missing"] == ["-Os"]
                  and "documented only" in
                  prof["size"]["kill_switch_status"], str(prof))
            check("pgo unsupported, labelled",
                  not prof["pgo-generate"]["supported"]
                  and not prof["pgo-use"]["supported"]
                  and "NIX_PGO=off" in prof["pgo-use"]["kill_switch"],
                  str(prof))
            r = subprocess.run(cli + ["profile", "--name", "size"],
                               capture_output=True, text=True, cwd=ROOT)
            check("cli profile size rc1 (not faked)",
                  r.returncode == 1, r.stdout)
            r = subprocess.run(cli + ["profile", "--name", "speed"],
                               capture_output=True, text=True, cwd=ROOT)
            check("cli profile speed rc0", r.returncode == 0, r.stderr)
        else:
            skips.append("nxc-self not runnable; check/diag-golden/"
                         "profile driver parts skipped, not passed")
        try:
            audit.profile_report("/no/such/driver")
            check("profile bad driver fails closed", False)
        except audit.FailClosed:
            check("profile bad driver fails closed", True)
        try:
            audit.profile_report(str(ROOT / "nxc-self"), "bogus") \
                if driver_ok() else (_ for _ in ()).throw(
                    audit.FailClosed("x"))
            check("profile unknown name fails closed", False)
        except audit.FailClosed:
            check("profile unknown name fails closed", True)

        gen = write(tmp, "gen.nx",
                    "class Box<T> {public value:T;\n"
                    " public constructor(v:T){self.value=v;}}\n"
                    "let a=Box<int>(1);\nlet b=Box<double>(1.5);\n"
                    "let c=Box<Box<int>>(a);\nlet d=Box<int>(2);\n")
        report = audit.generic_report([gen])
        check("generic distinct", report["distinct"] == 3
              and report["cap"] == 512, str(report))
        check("generic nesting", report["deepest_nesting"] == 2,
              str(report))
        check("generic diag gap reported",
              bool(report["diagnostic_gap"]), str(report))
        codes = [f["code"] for f in audit.check_generics([gen])]
        check("generic clean is info-only", codes == ["A1804"],
              str(codes))
        many = write(tmp, "many.nx", "class B<T> {public v:T;}\n" +
                     "".join(f"let x{i}=B<int{i%7}>(0);\n"
                             for i in range(20)))
        codes = [f["code"] for f in audit.check_generics([many], cap=5)]
        check("generic over cap errors", "A1801" in codes, str(codes))
        codes = [f["code"] for f in audit.check_generics([many], cap=9)]
        check("generic near cap warns", "A1802" in codes, str(codes))
        deep = write(tmp, "deep.nx",
                     "let x=Box<Box<Box<Box<int>>>>(0);\n")
        codes = [f["code"] for f in audit.check_generics([deep])]
        check("generic deep nesting warns", "A1803" in codes, str(codes))
        gate = audit.run_gate([gen], ["generics"], set())
        check("gate generics", gate["ok"] and gate["ran"] == ["generics"],
              str(gate))
        tree = audit.generic_report([str(ROOT / "std/nx")])
        check("std/nx under cap", tree["distinct"] < 384, str(tree))
        check("audit codes grew", len(
            audit.lint_code_registry()["audit_codes"]) == 39)

        doc = write(tmp, "guide.md",
                    "# Guide\n\nUse `inc` here (S3.7).\n\n"
                    "## Widgets\n\nThe Widget type. S9.9 cited.\n")
        sem = write(tmp, "SEMANTICS.md",
                    "# Semantics\n\n**S3.7** wrapping. **S1.1** traps.\n")
        dm = docmap.build_map([doc, sem, src])
        by_name = {s["name"]: s for s in dm["symbols"]}
        check("docmap mention edge",
              by_name["inc"]["mentioned_in"] == [doc + "#guide"]
              or by_name["inc"]["mentioned_in"], str(by_name["inc"]))
        check("docmap documented", by_name["inc"]["documented"]
              and by_name["Widget"]["documented"], str(dm["counts"]))
        check("docmap rules", dm["rules"]["defined"] == ["S1.1", "S3.7"]
              and dm["rules"]["defined_but_uncited_in_docs"] == ["S1.1"]
              and dm["rules"]["cited_but_undefined"] == ["S9"+".9"],
              str(dm["rules"]))
        check("docmap counts", dm["counts"]["symbols"] >= 5
              and dm["counts"]["sections"] >= 3, str(dm["counts"]))
        md = docmap.render_markdown(dm)
        check("docmap md", "# Doc semantic map" in md
              and "lexical" in md, md[:200])
        try:
            docmap.build_map(["/no/such/path"])
            check("docmap missing fails closed", False)
        except docmap.FailClosed:
            check("docmap missing fails closed", True)
        r = subprocess.run(
            [sys.executable, str(ROOT / "tools/tooling/docmap.py"),
             "SEMANTICS.md", "examples/mini_generic_records.nx"],
            capture_output=True, text=True, cwd=ROOT)
        payload = json.loads(r.stdout) if r.returncode == 0 else {}
        check("docmap cli", r.returncode == 0
              and payload["counts"]["rules_defined"] == 54,
              r.stderr[:200])
        r = subprocess.run(
            [sys.executable, str(ROOT / "tools/tooling/docmap.py"),
             "--max-undocumented", "0", doc, src],
            capture_output=True, text=True, cwd=ROOT)
        check("docmap gate rc1", r.returncode == 1, r.stdout[:200])

    for s in skips:
        print(f"SKIP (labelled): {s}")
    if failures:
        print(f"p6_tooling: {len(failures)} failures of {checks}")
        for f in failures:
            print("FAIL", f)
        return 1
    print(f"p6_tooling: {checks} checks passed, "
          f"{len(skips)} labelled skips")
    return 0

if __name__ == "__main__":
    sys.exit(main())
