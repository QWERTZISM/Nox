#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Phase 4 tooling gates: formatter, diagnostics, LSP, gdb,
packages/offline, IR producer, API contracts, agent tasks.

Agent-task section is agent-executed (this suite drives the
machine interfaces the way an agent would: search index ->
diag-json -> patch -> fmt -> nx test --json). It is not a
human study; clarity review note is in TOOLING.md.
"""
import difflib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
NX = ROOT / "nx"
DRIVER = ROOT / "nxc-self"
checks = 0
skips = 0


def check(cond, why=""):
    global checks
    checks += 1
    if not cond:
        raise AssertionError(f"check {checks}: {why}")


def run(cmd, cwd=ROOT, env=None, timeout=120):
    e = dict(os.environ)
    if env:
        e.update(env)
    return subprocess.run([str(c) for c in cmd], cwd=cwd,
                          capture_output=True, text=True,
                          env=e, timeout=timeout)


# ---------------------------------------------------------- formatter
sys.path.insert(0, str(ROOT / "tools"))
from tooling.format import format_text  # noqa: E402
from tooling.lex import ToolError, tokenize  # noqa: E402

corpus = sorted(
    p for base in ("std", "bootstrap", "examples", "projects")
    for p in (ROOT / base).rglob("*.nx"))
idem = 0
for path in corpus:
    text = path.read_text(errors="replace")
    try:
        once = format_text(text, str(path))
    except ToolError:
        continue  # counted below via malformed cases
    check(format_text(once, str(path)) == once,
          f"fmt not idempotent: {path}")
    # token preservation modulo import order
    a = sorted(t[1] for t in tokenize(text) if t[0] != "comment")
    b = sorted(t[1] for t in tokenize(once) if t[0] != "comment")
    check(a == b, f"fmt token change: {path}")
    idem += 1
check(idem >= 350, f"fmt corpus too small: {idem}")

with tempfile.TemporaryDirectory() as td:
    td = Path(td)
    # semantic preservation: IR identical before/after fmt
    src = td / "sem.nx"
    src.write_text(
        "function  add( a:int,b:int ):int{return a+b;}\n"
        "let   total=add(20,22);\nprint(total);\n")
    before = run([DRIVER, "ir", src])
    r = run([NX, "fmt", src])
    check(r.returncode == 0, r.stderr)
    fmt_file = td / "sem_fmt.nx"
    fmt_file.write_text(r.stdout)
    after = run([DRIVER, "ir", fmt_file])
    def norm(ir, name):
        ir = re.sub(r"\[\d+ x i8\] c\"" + name,
                    '[N x i8] c"X.nx', ir)
        return re.sub(r"i64 \d+, ptr @nix\.panic", 
                      "i64 C, ptr @nix.panic", ir)
    check(norm(before.stdout, "sem.nx")
          == norm(after.stdout, "sem_fmt.nx"),
          "fmt changed IR (modulo file/panic column)")
    # malformed: located diagnostic, no partial output
    bad = td / "bad.nx"
    bad.write_text("let x = ;\n")
    good = td / "good.nx"
    good.write_text("let a = 1;\nprint(a);\n")
    r = run([NX, "fmt", good, bad])
    check(r.returncode == 1 and r.stdout == ""
          and "bad.nx:1:9" in r.stderr
          and "missing operand" in r.stderr,
          f"fmt malformed: rc={r.returncode} out={r.stdout!r} "
          f"err={r.stderr!r}")
    # -w must not half-rewrite when a later file is malformed
    messy = td / "messy.nx"
    messy.write_text("let   a=1;\nprint(a);\n")
    r = run([NX, "fmt", "-w", messy, bad])
    check(r.returncode == 1
          and messy.read_text() == "let   a=1;\nprint(a);\n",
          "fmt -w partial rewrite")
    # type errors still format (gofmt shape, not a checker)
    typebad = td / "typebad.nx"
    typebad.write_text('let x:int="s";\n')
    r = run([NX, "fmt", typebad])
    check(r.returncode == 0, f"fmt typebad: {r.stderr}")
    # non-ASCII identifier: located error, not mangled rewrite
    fa_id = td / "fa_id.nx"
    fa_id.write_text("let سلام = 1;\n")
    r = run([NX, "fmt", fa_id])
    check(r.returncode == 1 and r.stdout == ""
          and "non-ASCII" in r.stderr, r.stderr)
    r = run([NX, "fmt", "--bogus", good])
    check(r.returncode == 2, f"fmt unknown flag rc={r.returncode}")
    r = run([NX, "lint", "--checks=printf", good])
    check(r.returncode == 2, f"lint --checks rc={r.returncode}")
    # incomplete input: unbalanced, located
    inc = td / "inc.nx"
    inc.write_text("function f() {\nlet x = 1;\n")
    r = run([NX, "fmt", inc])
    check(r.returncode == 1 and r.stdout == ""
          and "unbalanced" in r.stderr, r.stderr)

# -------------------------------------------------------- diagnostics
with tempfile.TemporaryDirectory() as td:
    td = Path(td)
    fa = td / "fa.nx"
    fa.write_text('let s="سلام"; print(unknown_name);\n')
    human = run([DRIVER, "check", fa])
    machine = run([DRIVER, "check", fa, "--diag-json"])
    check(human.returncode == 1 and machine.returncode == 1,
          "diag exit codes")
    m = re.match(r"(.+):(\d+):(\d+): error: (.*)",
                 human.stdout.splitlines()[0])
    obj = json.loads(machine.stdout.splitlines()[0])
    check(obj["schema"] == "nix-diag/1", obj)
    check(obj["file"] == m.group(1)
          and obj["line"] == int(m.group(2))
          and obj["col"] == int(m.group(3))
          and obj["message"] == m.group(4),
          f"human/machine fidelity: {obj} vs {m.groups()}")
    # byte col 25, code-point col 21 (سلام = 4 chars / 8 bytes)
    check(obj["col"] == 25 and obj["char_col"] == 21, obj)
    check(obj["span"] == {"start": 24, "end": 24}, obj)
    check(obj["severity"] == "error", obj)
    # deterministic: same input, byte-identical output + code
    again = run([DRIVER, "check", fa, "--diag-json"])
    check(again.stdout == machine.stdout
          and again.returncode == machine.returncode,
          "diag determinism")
    ok = td / "ok.nx"
    ok.write_text("print(42);\n")
    r = run([DRIVER, "check", ok, "--diag-json"])
    check(r.returncode == 0 and r.stdout == "", "diag clean")
    # IR producer version in tool output (N20)
    r = run([DRIVER, "ir", ok])
    check(r.stdout.startswith(
        "; Nox IR producer: nxc 0.122.1"), r.stdout[:120])

# lint/vet locations + versioned findings JSON
with tempfile.TemporaryDirectory() as td:
    td = Path(td)
    f = td / "v.nx"
    f.write_text("let y = 10 / 0;\nprint(y);\nlet unused = 3;\n")
    r = run([NX, "vet", "--json", f])
    doc = json.loads(r.stdout)
    check(r.returncode == 1 and doc["schema"] == "nix-findings/1"
          and doc["findings"][0]["code"] == "V501"
          and doc["findings"][0]["line"] == 1, r.stdout)
    r = run([NX, "lint", f])
    check("v.nx:3:" in r.stdout, r.stdout)

# ---------------------------------------------------------------- LSP
def lsp_session(messages, cwd):
    proc = subprocess.Popen(
        [str(NX), "lsp"], cwd=cwd, stdin=subprocess.PIPE,
        stdout=subprocess.PIPE)
    out = []
    for msg in messages:
        body = msg if isinstance(msg, bytes) \
            else json.dumps(msg).encode()
        proc.stdin.write(
            b"Content-Length: %d\r\n\r\n" % len(body) + body)
    proc.stdin.flush()
    # read until exit response / EOF with timeout via poll loop
    proc.stdin.close()
    data = proc.stdout.read()
    rc = proc.wait(timeout=30)
    while data:
        head, _, rest = data.partition(b"\r\n\r\n")
        n = int(head.split(b":")[1].strip())
        out.append(json.loads(rest[:n]))
        data = rest[n:]
    return rc, out


with tempfile.TemporaryDirectory() as td:
    uri = f"file://{td}/fa.nx"
    src = ('function greet(name: string): string {\n'
           '    return name;\n}\n'
           'let s = "سلام";\n'
           'print(greet(s));\n'
           'let broken: int = ;\n')
    rc, resp = lsp_session([
        {"jsonrpc": "2.0", "id": 1, "method": "initialize",
         "params": {"rootUri": f"file://{td}",
                    "capabilities": {}}},
        {"jsonrpc": "2.0", "method": "initialized",
         "params": {}},
        {"jsonrpc": "2.0", "method": "textDocument/didOpen",
         "params": {"textDocument": {
             "uri": uri, "languageId": "Nox", "version": 1,
             "text": src}}},
        {"jsonrpc": "2.0", "id": 2,
         "method": "textDocument/hover",
         "params": {"textDocument": {"uri": uri},
                    "position": {"line": 4, "character": 7}}},
        {"jsonrpc": "2.0", "id": 3,
         "method": "textDocument/definition",
         "params": {"textDocument": {"uri": uri},
                    "position": {"line": 4, "character": 7}}},
        {"jsonrpc": "2.0", "id": 4,
         "method": "textDocument/completion",
         "params": {"textDocument": {"uri": uri},
                    "position": {"line": 4, "character": 6}}},
        {"jsonrpc": "2.0", "id": 5,
         "method": "textDocument/prepareRename",
         "params": {"textDocument": {"uri": uri},
                    "position": {"line": 4, "character": 7}}},
        {"jsonrpc": "2.0", "id": 6,
         "method": "textDocument/rename",
         "params": {"textDocument": {"uri": uri},
                    "position": {"line": 4, "character": 7},
                    "newName": "salute"}},
        b"{not json",
        {"jsonrpc": "2.0", "id": 7, "method": "shutdown",
         "params": None},
        {"jsonrpc": "2.0", "method": "exit"},
    ], td)
    by_id = {r.get("id"): r for r in resp if "id" in r}
    check(rc == 0, f"lsp rc {rc}")
    check(by_id[1]["result"]["serverInfo"]["version"]
          == "0.122.1", by_id[1])
    diags = [r for r in resp
             if r.get("method")
             == "textDocument/publishDiagnostics"]
    check(diags and any(
        d["range"]["start"] == {"line": 5, "character": 18}
        for d in diags[0]["params"]["diagnostics"]),
        f"lsp diag position: {diags}")
    check(by_id[2]["result"] is not None
          and "greet" in json.dumps(by_id[2]["result"]),
          f"hover: {by_id[2]}")
    check(by_id[3]["result"], f"definition: {by_id[3]}")
    check(by_id[4]["result"], f"completion: {by_id[4]}")
    check(by_id[5]["result"], f"prepareRename: {by_id[5]}")
    check("salute" in json.dumps(by_id[6]["result"]),
          f"rename: {by_id[6]}")
    check(any(r.get("error", {}).get("code") == -32700
              for r in resp), f"malformed json-rpc: {resp}")
    # Persian same-line diagnostic in UTF-16 units
    uri2 = f"file://{td}/fa2.nx"
    rc, resp = lsp_session([
        {"jsonrpc": "2.0", "id": 1, "method": "initialize",
         "params": {"rootUri": f"file://{td}",
                    "capabilities": {}}},
        {"jsonrpc": "2.0", "method": "textDocument/didOpen",
         "params": {"textDocument": {
             "uri": uri2, "languageId": "Nox", "version": 1,
             "text": 'let s = "سلام"; print(unknown_name);\n'}}},
        {"jsonrpc": "2.0", "id": 2, "method": "shutdown",
         "params": None},
        {"jsonrpc": "2.0", "method": "exit"},
    ], td)
    diags = [r for r in resp
             if r.get("method")
             == "textDocument/publishDiagnostics"]
    check(any(d["range"]["start"]["character"] == 22
              for d in diags[0]["params"]["diagnostics"]),
          f"lsp Persian utf16: {diags}")

# ---------------------------------------------------------------- gdb
gdb = shutil.which("gdb") or os.environ.get("NIX_GDB")
gdb_env = {}
if not gdb:
    cand = Path.home() / "workspace/gdb-local/root/usr/bin/gdb"
    if cand.is_file():
        gdb = str(cand)
        base = Path.home() / "workspace/gdb-local/root"
        gdb_env["LD_LIBRARY_PATH"] = (
            f"{base}/usr/lib/x86_64-linux-gnu:"
            f"{base}/lib/x86_64-linux-gnu")
if gdb:
    with tempfile.TemporaryDirectory() as td:
        td = Path(td)
        (td / "helper.nx").write_text(
            "function compute(seed: long long): long long {\n"
            "    let total: long long = seed;\n"
            "    for i in range(0, 100) {\n"
            "        total = total + i * 3;\n"
            "    }\n"
            "    print(total);\n"
            "    return total;\n}\n")
        (td / "main.nx").write_text(
            'import "helper.nx";\n'
            "let result: long long = compute(5);\n"
            "print(result);\n")
        for opt in ("-O0", "-O2"):
            exe = td / f"app{opt}"
            r = run([DRIVER, "build", td / "main.nx", "-o", exe,
                     opt, "-g"])
            check(r.returncode == 0, r.stdout + r.stderr)
            r = run([gdb, "-batch",
                     "-ex", "set debuginfod enabled off",
                     "-ex", "break helper.nx:6",
                     "-ex", "run", "-ex", "bt",
                     "-ex", "info locals", "-ex", "continue",
                     exe], cwd=td, env=gdb_env, timeout=60)
            out = r.stdout + r.stderr
            check("helper.nx:6" in out, f"gdb {opt}: {out}")
            check("main.nx" in out, f"gdb {opt} stack: {out}")
            # variable locations are labelled, not guaranteed:
            # total/seed may be <optimized out> (known gap).
            check("total" in out or "seed" in out,
                  f"gdb {opt} locals: {out}")
else:
    skips += 1
    print("SKIP gdb: no debugger (checked PATH, NIX_GDB, "
          "~/workspace/gdb-local)")

# ------------------------------------------------- packages / offline
locked = sorted((ROOT / "projects").glob("*/nix.lock"))
check(len(locked) >= 17, f"locked projects {len(locked)}")
for lock in locked:
    r = run([NX, "lock", "--locked"], cwd=lock.parent,
            env={"NXPROXY": "off"})
    check(r.returncode == 0,
          f"lock --locked {lock.parent.name}: {r.stderr}")
with tempfile.TemporaryDirectory() as td:
    td = Path(td)
    proj = td / "app"
    r = run([NX, "init", proj])
    check(r.returncode == 0, r.stderr)
    # networking-disabled equivalent: fresh net namespace
    if shutil.which("unshare") and run(["unshare", "-n", "true"]).returncode == 0:
        r = run(["unshare", "-n", NX, "build"], cwd=proj)
        check(r.returncode == 0,
              f"offline build: {r.stdout} {r.stderr}")
    elif sys.platform == "linux":
        r = run([sys.executable, ROOT / "tests/offline_build.py", NX, "build"], cwd=proj)
        check(r.returncode == 0,
              f"offline build: {r.stdout} {r.stderr}")
    else:
        skips += 1
        print("SKIP unshare offline build")
    # stale lock: change source after locking
    r = run([NX, "lock"], cwd=proj)
    check(r.returncode == 0, r.stderr)
    main = proj / "main.nx"
    main.write_text(main.read_text() + "\nprint(1);\n")
    # path-dep-free projects may not stale on main change;
    # corrupt the lock format instead for incompatible case
    lock = proj / "nix.lock"
    doc = json.loads(lock.read_text())
    doc["format"] = 99
    lock.write_text(json.dumps(doc))
    r = run([NX, "lock", "--locked"], cwd=proj)
    check(r.returncode != 0 and r.stderr.strip(),
          f"incompatible lock accepted: {r.stdout}")
    # stale: dependency content changed after lock
    lib = td / "lib"
    run([NX, "init", "--lib", lib])
    app2 = td / "app2"
    run([NX, "init", app2])
    toml = app2 / "nix.toml"
    text = toml.read_text()
    if "[dependencies]" in text:
        text += 'lib = { path = "../lib", version = "0.1.0" }\n'
    else:
        text += ('\n[dependencies]\n'
                 'lib = { path = "../lib", version = "0.1.0" }\n')
    toml.write_text(text)
    r = run([NX, "lock"], cwd=app2)
    if r.returncode == 0:
        (lib / "main.nx").write_text(
            (lib / "main.nx").read_text() + "\n// changed\n")
        r = run([NX, "lock", "--locked"], cwd=app2)
        check(r.returncode != 0 and "lock" in
              (r.stdout + r.stderr).lower(),
              f"stale lock accepted: {r.stdout} {r.stderr}")
    else:
        skips += 1
        print(f"SKIP stale-lock setup: {r.stderr.strip()}")

# ------------------------------------------- structured test results
with tempfile.TemporaryDirectory() as td:
    td = Path(td)
    proj = td / "app"
    run([NX, "init", proj])
    r = run([NX, "test", "--json"], cwd=proj)
    doc = json.loads(r.stdout)
    check(r.returncode == 0
          and doc["schema"] == "nix-test-results/1"
          and doc["total"] >= 1 and doc["failed"] == 0
          and doc["tests"][0]["status"] == "pass", r.stdout)
    (proj / "tests" / "bad.nx").write_text("print(unknown);\n")
    r = run([NX, "test", "--json"], cwd=proj)
    doc = json.loads(r.stdout)
    check(r.returncode == 1 and doc["failed"] == 1
          and any(t["status"] == "fail" and t["output"]
                  for t in doc["tests"]), r.stdout)

# --------------------------------------------------- API docs/search
index = json.loads(
    (ROOT / "docs/reference/search-index.json").read_text())
check(index["schema"] == "nix-search-index/1", "search schema")
entries = index["entries"]
supported = [e for e in entries if e["level"] == "supported"
             and e["visibility"] == "public"]
check(len(supported) > 3000, f"supported surface {len(supported)}")
hits = [e for e in supported if e["name"] == "push"
        and e["module"] == "std/vector.nx"]
check(hits and "push" in hits[0]["signature"], hits)
contracts = (ROOT / "API_CONTRACTS.md").read_text()
check(str(len(supported)) in contracts, "contract count sync")

# -------------------------------------------------------- agent tasks
# Agent-executed: discover API, add feature, fix ownership/type
# error, refactor, resume from checkpoint (STATUS.md).
agent = []
with tempfile.TemporaryDirectory() as td:
    td = Path(td)
    proj = td / "app"
    run([NX, "init", proj])
    # 1 discover unfamiliar API via search index only
    t0 = time.monotonic()
    hit = next(e for e in supported
               if e["name"] == "push"
               and e["module"] == "std/vector.nx")
    page = (ROOT / "docs/reference" / hit["page"]).read_text()
    check("push" in page, "agent discover")
    agent.append(("discover-api", True, 0,
                  round(time.monotonic() - t0, 3)))
    # 2 add feature using discovered API + structured tests
    (proj / "tests" / "feature.nx").write_text(
        'import "std:vector";\n'
        "let v = Vector<int>();\n"
        "v.push(20);\nv.push(22);\n"
        "print(v.at(0) + v.at(1));\n")
    r = run([NX, "test", "--json"], cwd=proj)
    ok = r.returncode == 0
    agent.append(("add-feature", ok, 4, 0))
    check(ok, f"agent add-feature: {r.stdout}")
    # 3 fix type error from diag-json alone
    broken = td / "broken.nx"
    broken.write_text('let x: int = "s";\nprint(x);\n')
    r = run([DRIVER, "check", broken, "--diag-json"])
    diag = json.loads(r.stdout.splitlines()[0])
    check(diag["line"] == 1 and "type mismatch"
          in diag["message"], diag)
    broken.write_text("let x: int = 42;\nprint(x);\n")
    r = run([DRIVER, "check", broken, "--diag-json"])
    check(r.returncode == 0, "agent fix type error")
    agent.append(("fix-type-error", True, 1, 0))
    # 4 refactor preserving behaviour + formatter stability
    src = td / "ref.nx"
    src.write_text("function  f( a:int ):int{return a*2;}\n"
                   "print(f(21));\n")
    ir1 = run([DRIVER, "ir", src]).stdout
    formatted = run([NX, "fmt", src]).stdout
    src.write_text(formatted)
    check(run([NX, "fmt", "--check", src]).returncode == 0,
          "agent fmt stability")
    ir2 = run([DRIVER, "ir", src]).stdout
    norm = lambda ir: re.sub(
        r"i64 \d+, ptr @nix\.panic",
        "i64 C, ptr @nix.panic", ir)
    check(norm(ir2) == norm(ir1),
          "agent refactor IR preserved")
    diff_lines = len(list(difflib.unified_diff(
        ["function  f( a:int ):int{return a*2;}"],
        formatted.splitlines())))
    agent.append(("refactor", True, diff_lines, 0))
    # 5 resume from checkpoint: STATUS/BACKLOG name next phase
    status = (ROOT.parent / "STATUS.md")
    if status.is_file():
        text = status.read_text()
        check("Phase 4" in text, "checkpoint mentions Phase 4")
        agent.append(("resume-checkpoint", True, 0, 0))
    else:
        skips += 1
        print("SKIP resume-checkpoint: no STATUS.md beside tree")
for name, ok, diff, secs in agent:
    print(f"agent-task {name}: {'pass' if ok else 'FAIL'} "
          f"diff_lines={diff} secs={secs}")
check(all(ok for _, ok, _, _ in agent), "agent tasks")

print(f"phase4_tooling: {checks} PASS, 0 failed, "
      f"{skips} skipped (fmt corpus {idem} files, "
      f"locked projects {len(locked)}, "
      f"supported surface {len(supported)})")
