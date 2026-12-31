#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Item 28 tranche E: tools/targets audit (local only).

Depth, labelled exactly:
- Duplicate-extern dedup regressions on BOTH frontends
  (identical redeclaration accepted + executed, conflicting
  signature / extern-vs-definition still rejected, one LLVM
  declare emitted), plus co-import of the six named pairs and
  of all 22 std modules that redeclare a shared extern.
- Every `nx` subcommand exercised in a temp project or on
  temp files (init/lock/check/build/run/test/compile/fmt/
  lint/vet/effects/doc/lsp/derive/cheader/profile/guide/map/
  show/cover/proxy/registry-offline). Registry/proxy network
  paths are NOT run (no registry configured; labelled).
- Formatter idempotence on a sample of shipped .nx files,
  LSP JSON-RPC session, -g DWARF sections (no gdb/lldb on
  host: interactive debugger session is SKIP-labelled),
  effects unknown/extern/hidden, derive generate+compile+run,
  C transpiler, safety profile, WCET estimate probes.
- Targets: obj for x86_64/aarch64/armv7/riscv64/windows/
  macos/macos-arm64/wasm32 (magic verified), freestanding
  obj for avr/msp430/cortex-m firmware, executable builds
  for windows/macos/macos-arm64/wasm32/aarch64 (magic only;
  native Windows/macOS execution is OWED, not claimed),
  wasm executed under Node WASI and, when a headless Chrome
  is present, in a real browser via the wasm-demo shim.
  Embedded/kernel/GPU execution depth lives in the existing
  suites rerun alongside this one (item19/item21/kernel).
"""
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SELF = str(ROOT / "nxc-self")
SEED = str(ROOT / "nixc")
NX = str(ROOT / "nx")
checks = 0
failures = []
skips = []
areas = {}


def check(area, name, ok, detail=""):
    global checks
    checks += 1
    a = areas.setdefault(area, [0, 0, 0])
    if ok:
        a[0] += 1
    else:
        a[1] += 1
        failures.append(f"{area}/{name}: {detail}")
        print(f"FAIL {area}/{name}: {detail}")


def skip(area, name, reason):
    a = areas.setdefault(area, [0, 0, 0])
    a[2] += 1
    skips.append(f"{area}/{name}: {reason}")
    print(f"SKIP {area}/{name}: {reason}")


def run(args, cwd=ROOT, timeout=120, inp=None, env=None):
    e = dict(os.environ)
    if env:
        e.update(env)
    return subprocess.run(args, capture_output=True, text=True,
                          timeout=timeout, cwd=cwd, input=inp, env=e)


# ---------------------------------------------------------- dedup
DEDUP_CASES = [
    ("ident", True,
     "extern function sqrt(x:double):double;\n"
     "extern function sqrt(y:double):double;\n"
     "unsafe { print(sqrt(16.0)); }\n"),
    ("ident3", True,
     "extern function sqrt(x:double):double;\n" * 3 +
     "unsafe { print(sqrt(9.0)); }\n"),
    ("alias_ident", True,
     "extern function g(x:long long):long long;\n"
     "extern function g(x:int64_t):int64_t;\nprint(1);\n"),
    ("conflict_ret", False,
     "extern function sqrt(x:double):double;\n"
     "extern function sqrt(x:double):float;\nprint(1);\n"),
    ("conflict_param", False,
     "extern function sqrt(x:double):double;\n"
     "extern function sqrt(x:float):double;\nprint(1);\n"),
    ("conflict_arity", False,
     "extern function sqrt(x:double):double;\n"
     "extern function sqrt(x:double,y:double):double;\nprint(1);\n"),
    ("extern_then_def", False,
     "extern function f(x:int):int;\n"
     "function f(x:int):int { return x; }\nprint(f(1));\n"),
    ("def_then_extern", False,
     "function f(x:int):int { return x; }\n"
     "extern function f(x:int):int;\nprint(f(1));\n"),
    ("dup_param_in_dup", False,
     "extern function sqrt(x:double):double;\n"
     "extern function sqrt(x:double,x:double):double;\nprint(1);\n"),
]

COIMPORT_PAIRS = [
    ("std/watch.nx", "std/stream.nx"),
    ("std/terminal.nx", "std/nx/os.nx"),
    ("std/walk.nx", "std/nx/seam.nx"),
    ("std/ui_host.nx", "std/nui/platform_x11.nx"),
    ("std/nx/asyncio.nx", "std/web/server.nx"),
    ("std/nx/math.nx", "std/nui/render.nx"),
]
COIMPORT_ALL22 = [
    "std/async.nx", "std/host.nx", "std/nui/platform_mac.nx",
    "std/nui/platform_x11.nx", "std/nui/render.nx",
    "std/nx/asyncio.nx", "std/nx/common.nx", "std/nx/io.nx",
    "std/nx/locale.nx", "std/nx/math.nx", "std/nx/os.nx",
    "std/nx/random.nx", "std/nx/seam.nx", "std/nx/sys.nx",
    "std/nx/time.nx", "std/pty.nx", "std/stream.nx",
    "std/terminal.nx", "std/ui_host.nx", "std/walk.nx",
    "std/watch.nx", "std/web/server.nx",
]


def dedup(tmp):
    for name, ok, src in DEDUP_CASES:
        p = tmp / f"{name}.nx"
        p.write_text(src)
        for tag, drv in (("self", SELF), ("seed", SEED)):
            r = run([drv, "check", str(p)])
            check("dedup", f"{name}-{tag}",
                  (r.returncode == 0) == ok,
                  f"rc={r.returncode} {r.stderr[:300]}")
            if not ok and name.startswith("conflict"):
                check("dedup", f"{name}-{tag}-msg",
                      "conflicting extern signature" in (r.stdout + r.stderr),
                      r.stderr[:300])
    # executed + exactly one declare in IR (self; seed ir
    # writes out.ll, a labelled pre-existing divergence)
    exe = tmp / "ident_exe"
    r = run([SELF, "build", str(tmp / "ident.nx"), "-o", str(exe)])
    out = run([str(exe)]) if r.returncode == 0 else None
    check("dedup", "ident-executed",
          out is not None and out.stdout.strip() == "4",
          r.stderr[:300])
    r = run([SELF, "ir", str(tmp / "ident3.nx")])
    check("dedup", "one-declare",
          r.stdout.count("declare double @sqrt") == 1,
          r.stdout[:500])
    # co-import pairs + all 22 (frontend; seed cannot import
    # hosted std seam modules, labelled in evidence)
    src_file = ROOT / "item28e_co_tmp.nx"
    try:
        for a, b in COIMPORT_PAIRS:
            src_file.write_text(
                f'import "{a}";\nimport "{b}";\nprint(1);\n')
            r = run([SELF, "check", str(src_file)], timeout=180)
            check("dedup", f"coimport-{Path(a).stem}+{Path(b).stem}",
                  r.returncode == 0, r.stderr[:300])
        src_file.write_text(
            "".join(f'import "{m}";\n' for m in COIMPORT_ALL22)
            + "print(1);\n")
        r = run([SELF, "check", str(src_file)], timeout=300)
        check("dedup", "coimport-all22", r.returncode == 0,
              r.stderr[:300])
    finally:
        src_file.unlink(missing_ok=True)


# ------------------------------------------------------- nx project
def nx_project(tmp):
    proj = tmp / "proj"
    proj.mkdir()
    r = run([NX, "init", "."], cwd=proj)
    check("nx", "init", r.returncode == 0
          and (proj / "main.nx").is_file()
          and (proj / "nix.toml").is_file(), r.stderr[:300])
    r = run([NX, "init", "."], cwd=proj)
    check("nx", "init-again-labelled", r.returncode != 0
          or "exist" in (r.stdout + r.stderr).lower(),
          f"rc={r.returncode} {r.stdout} {r.stderr}")
    for args, needle in [
            (["lock"], "Locked"), (["lock", "--locked"], "Verified"),
            (["check"], None), (["build"], "build"),
            (["run"], "42"), (["test"], "PASS")]:
        r = run([NX, *args], cwd=proj, timeout=180)
        check("nx", "-".join(args), r.returncode == 0
              and (needle is None or needle in r.stdout),
              f"rc={r.returncode} {r.stdout[:200]} {r.stderr[:200]}")
    r = run([NX, "test", "--json"], cwd=proj, timeout=180)
    try:
        data = json.loads(r.stdout)
        ok = data["schema"] == "nix-test-results/1" \
            and data["passed"] == 1 and data["failed"] == 0
    except (ValueError, KeyError):
        ok = False
    check("nx", "test-json", r.returncode == 0 and ok, r.stdout[:300])
    # broken project: check/test must fail, not pass silently
    (proj / "main.nx").write_text("print(missing_name);\n")
    r = run([NX, "check", "--rebuild"], cwd=proj, timeout=180)
    check("nx", "check-broken-fails", r.returncode != 0,
          f"rc={r.returncode}")
    # compile cache: build twice, second is a cache hit path
    src = tmp / "hello.nx"
    src.write_text("print(42);\n")
    cache = tmp / "cache"
    for i in (1, 2):
        r = run([NX, "compile", "--cache-dir", str(cache),
                 "build", str(src), "-o", str(tmp / "hello_exe")],
                timeout=180)
        check("nx", f"compile-{i}", r.returncode == 0,
              r.stderr[:300])
    r = run([str(tmp / "hello_exe")])
    check("nx", "compile-run", r.stdout.strip() == "42", r.stdout)
    check("nx", "hello-6120",
          (tmp / "hello_exe").stat().st_size == 6120,
          str((tmp / "hello_exe").stat().st_size))
    # offline registry/proxy: clean labelled error, no traceback
    for args in (["search", "foo"], ["info", "foo"]):
        r = run([NX, *args], env={"NIX_REGISTRY_URL": ""})
        check("nx", "-".join(args) + "-offline",
              r.returncode != 0 and "Traceback" not in r.stderr,
              r.stderr[:300])
    r = run([NX, "proxy"], inp="")
    check("nx", "proxy-usage", r.returncode == 2
          and "Traceback" not in r.stderr, r.stderr[:300])
    for args in (["guide"], ["map", "std/text.nx"],
                 ["show", "concat"]):
        r = run([NX, *args], timeout=60)
        check("nx", "-".join(args), r.returncode == 0
              and len(r.stdout) > 20,
              f"rc={r.returncode} {r.stderr[:200]}")


TOOL_SRC = """import "std/text.nx";
import "std/result.nx";
// greet someone
function greet(name:string):string { return concat("hi ",name); }
function unused_fn(x:int):int { let y:int=x+1; return x; }
function divz():int { return 10/0; }
print(greet("bob"));
"""


def nx_tools(tmp):
    p = tmp / "tool.nx"
    p.write_text(TOOL_SRC)
    r = run([NX, "fmt", str(p)])
    check("fmt", "stdout-sorts-imports",
          r.returncode == 0
          and r.stdout.index("result") < r.stdout.index("text"),
          r.stdout[:300])
    r2 = run([NX, "fmt", "-"], inp=r.stdout)
    check("fmt", "idempotent-stdin", r2.stdout == r.stdout,
          r2.stdout[:300])
    for args, want_rc in [(["fmt", "-l", str(p)], 1),
                          (["fmt", "-d", str(p)], 1),
                          (["fmt", "--check", str(p)], 1),
                          (["fmt", "--bogus", str(p)], 2),
                          (["fmt", "/nonexistent.nx"], 1)]:
        r = run([NX, *args])
        check("fmt", "-".join(args[1:2]) or "x",
              r.returncode == want_rc
              and "Traceback" not in r.stderr,
              f"rc={r.returncode} {r.stderr[:200]}")
    q = tmp / "fmtw.nx"
    q.write_text("let x=1;\n")
    r = run([NX, "fmt", "-w", str(q)])
    check("fmt", "write", r.returncode == 0
          and q.read_text() == "let x = 1;\n", q.read_text())
    # idempotence over a sample of shipped corpus
    sample = sorted((ROOT / "std").rglob("*.nx"))[::12]
    bad = []
    for f in sample:
        once = run([NX, "fmt", str(f)], timeout=60)
        twice = run([NX, "fmt", "-"], inp=once.stdout, timeout=60)
        if once.returncode != 0 or twice.stdout != once.stdout:
            bad.append(str(f))
    check("fmt", f"corpus-idempotent-{len(sample)}", not bad,
          ",".join(bad[:5]))
    r = run([NX, "lint", str(p)])
    check("lint", "unused", r.returncode == 1 and "L001" in r.stdout,
          r.stdout[:300])
    r = run([NX, "vet", str(p)])
    check("vet", "unused+divzero", r.returncode == 1
          and "V301" in r.stdout and "V501" in r.stdout,
          r.stdout[:300])
    r = run([NX, "vet", "--json", str(p)])
    try:
        ok = json.loads(r.stdout)["schema"] == "nix-findings/1"
    except (ValueError, KeyError):
        ok = False
    check("vet", "json", ok, r.stdout[:200])
    r = run([NX, "vet", "--checks=divzero", str(p)])
    check("vet", "checks-filter", "V501" in r.stdout
          and "V301" not in r.stdout, r.stdout[:300])
    clean = tmp / "clean.nx"
    clean.write_text("function f(x:int):int { return x + 1; }\n"
                     "print(f(1));\n")
    for cmd in ("lint", "vet"):
        r = run([NX, cmd, str(clean)])
        check(cmd, "clean-passes", r.returncode == 0,
              r.stdout[:200] + r.stderr[:200])
    r = run([NX, "doc", str(p)])
    check("doc", "markdown", r.returncode == 0
          and "function `greet`" in r.stdout
          and "greet someone" in r.stdout, r.stdout[:300])
    out = tmp / "doc.md"
    r = run([NX, "doc", "-o", str(out), str(p)])
    check("doc", "to-file", r.returncode == 0 and out.is_file(),
          r.stderr[:200])
    # cheader: translate + clean errors (regression: traceback)
    hdr = tmp / "x.h"
    hdr.write_text("int add(int a, int b);\n"
                   "double scale(double v, int n);\n"
                   "int printf_like(const char *fmt, ...);\n")
    r = run([NX, "cheader", str(hdr)])
    check("cheader", "translate", r.returncode == 0
          and "extern function add(a:int,b:int):int;" in r.stdout,
          r.stdout[:300] + r.stderr[:200])
    for args, want in [(["cheader", "--help"], 0),
                       (["cheader", "/nonexistent.h"], 1)]:
        r = run([NX, *args])
        check("cheader", args[1], r.returncode == want
              and "Traceback" not in r.stderr, r.stderr[:200])
    # profile flame/top + clean errors (regression: traceback)
    folded = tmp / "cpu.folded"
    folded.write_text("main;work;leaf 10\nmain;work;other 5\n")
    r = run([NX, "profile", "top", str(folded)])
    check("profile", "top", r.returncode == 0
          and "leaf" in r.stdout, r.stdout[:300])
    svg = tmp / "flame.svg"
    r = run([NX, "profile", "flame", str(folded), "-o", str(svg)])
    check("profile", "flame", r.returncode == 0 and svg.is_file()
          and "<svg" in svg.read_text(), r.stderr[:200])
    for args in (["profile", "flame", "/nonexistent"],
                 ["profile", "top", "--limit"],
                 ["profile", "top", "--limit", "abc", str(folded)],
                 ["profile", "bogus"]):
        r = run([NX, *args])
        check("profile", "-".join(args[1:]),
              r.returncode != 0 and "Traceback" not in r.stderr,
              r.stderr[:200])
    # cover
    prof = tmp / "cov.profile"
    prof.write_text("mode: count\ndemo.nx:1.1,1.2 1 1\n"
                    "demo.nx:2.1,2.2 1 0\n")
    demo = tmp / "demo.nx"
    demo.write_text("function f(x:int):int {\n    return x;\n}\n"
                    "print(f(1));\n")
    r = run([NX, "cover", str(prof), str(demo)])
    check("cover", "report", r.returncode in (0, 1)
          and "lines" in r.stdout, r.stdout[:300] + r.stderr[:200])
    r = run([NX, "cover", "/nonexistent", str(demo)])
    check("cover", "missing-clean", r.returncode == 2
          and "Traceback" not in r.stderr, r.stderr[:200])


def effects_derive(tmp):
    src = tmp / "eff.nx"
    src.write_text(
        "extern function host_ping(x:int):int;\n"
        "function pure_fn(x:int):int { return x + 1; }\n"
        "function uses_extern(x:int):int {\n"
        "    unsafe { return host_ping(x); }\n}\n"
        "function uses_unknown(x:int):int { return mystery(x); }\n"
        "print(pure_fn(1));\n")
    r = run([NX, "effects", "--json", str(src)])
    try:
        fns = {f["name"]: f for f in json.loads(r.stdout)["functions"]}
        ok = (fns["pure_fn"]["effects"] == []
              and fns["pure_fn"]["unknown"] is False
              and fns["uses_extern"]["unknown"] is False
              and "ffi" in fns["uses_extern"]["effects"]
              and "unsafe" in fns["uses_extern"]["effects"]
              and fns["uses_unknown"]["unknown"] is True
              and "ffi" in fns["uses_unknown"]["effects"])
    except (ValueError, KeyError):
        ok = False
    check("effects", "pure-vs-top", r.returncode == 0 and ok,
          r.stdout[:500])
    r = run([NX, "effects", "--strict", str(src)])
    check("effects", "strict-fails-on-unknown", r.returncode == 1,
          f"rc={r.returncode}")
    # derive: generate in place, compile, run
    model = ROOT / "item28e_derive_tmp.nx"
    exe = tmp / "derive_exe"
    try:
        model.write_text(
            "// derive: eq, hash, clone, debug, json\n"
            "struct Point { x: int; y: int; }\n"
            "let p = Point(3, 4);\n"
            "let q = point_clone(p);\n"
            "print(point_eq(p, q));\n"
            "print(point_hash(p) == point_hash(q));\n"
            "let dbg = point_debug(p);\n"
            "print(dbg.to_string());\n")
        r = run([NX, "derive", str(model)], timeout=60)
        check("derive", "generate", r.returncode == 0,
              r.stdout[:200] + r.stderr[:300])
        r = run([SELF, "build", str(model), "-o", str(exe)],
                timeout=180)
        out = run([str(exe)]) if r.returncode == 0 else None
        check("derive", "compile-run",
              out is not None
              and out.stdout.splitlines()[:2] == ["true", "true"]
              and "Point" in out.stdout,
              r.stderr[:500])
        bad = tmp / "derive_bad.nx"
        bad.write_text("// derive: eq, teleport\n"
                       "struct P { x: int; }\n")
        before = bad.read_text()
        r = run([NX, "derive", str(bad)])
        check("derive", "bad-derive-clean",
              r.returncode != 0 and bad.read_text() == before,
              f"rc={r.returncode} {r.stderr[:200]}")
    finally:
        model.unlink(missing_ok=True)


def lsp(tmp):
    src = tmp / "main.nx"
    text = ("// Adds two numbers.\n"
            "function add(a:int,b:int):int {\n"
            "    return a+b;\n}\nprint(add(1,2));\n")
    src.write_text(text)
    uri = src.as_uri()
    msgs = [
        {"jsonrpc": "2.0", "id": 1, "method": "initialize",
         "params": {}},
        {"jsonrpc": "2.0", "method": "initialized", "params": {}},
        {"jsonrpc": "2.0", "method": "textDocument/didOpen",
         "params": {"textDocument": {"uri": uri, "text": text}}},
        {"jsonrpc": "2.0", "id": 2, "method": "textDocument/hover",
         "params": {"textDocument": {"uri": uri},
                    "position": {"line": 4, "character": 7}}},
        {"jsonrpc": "2.0", "id": 3,
         "method": "textDocument/definition",
         "params": {"textDocument": {"uri": uri},
                    "position": {"line": 4, "character": 7}}},
        {"jsonrpc": "2.0", "id": 4,
         "method": "textDocument/completion",
         "params": {"textDocument": {"uri": uri},
                    "position": {"line": 4, "character": 7}}},
        {"jsonrpc": "2.0", "id": 5,
         "method": "textDocument/documentSymbol",
         "params": {"textDocument": {"uri": uri}}},
        {"jsonrpc": "2.0", "id": 6,
         "method": "textDocument/formatting",
         "params": {"textDocument": {"uri": uri}, "options": {}}},
        {"jsonrpc": "2.0", "id": 7, "method": "shutdown"},
        {"jsonrpc": "2.0", "method": "exit"},
    ]
    payload = b""
    for m in msgs:
        body = json.dumps(m).encode()
        payload += b"Content-Length: %d\r\n\r\n" % len(body) + body
    proc = subprocess.run([NX, "lsp"], input=payload,
                          capture_output=True, timeout=120, cwd=tmp)
    responses = []
    out = proc.stdout
    while out:
        head, _, rest = out.partition(b"\r\n\r\n")
        m = re.search(rb"Content-Length: (\d+)", head)
        if not m:
            break
        length = int(m.group(1))
        responses.append(json.loads(rest[:length]))
        out = rest[length:]
    by_id = {r.get("id"): r for r in responses if "id" in r}
    check("lsp", "exit-0", proc.returncode == 0,
          proc.stderr[:300].decode(errors="replace"))
    caps = by_id.get(1, {}).get("result", {}).get("capabilities", {})
    check("lsp", "capabilities", bool(caps.get("hoverProvider"))
          and bool(caps.get("documentFormattingProvider")),
          str(caps)[:300])
    diags = [r for r in responses
             if r.get("method") == "textDocument/publishDiagnostics"]
    check("lsp", "clean-diagnostics",
          bool(diags) and diags[0]["params"]["diagnostics"] == [],
          str(diags)[:300])
    check("lsp", "hover", "function add" in json.dumps(
        by_id.get(2, {})), str(by_id.get(2))[:300])
    check("lsp", "definition", by_id.get(3, {}).get(
        "result", {}).get("range", {}).get("start", {}).get(
        "line") == 1, str(by_id.get(3))[:300])
    check("lsp", "completion", by_id.get(4, {}).get("result")
          is not None, str(by_id.get(4))[:300])
    check("lsp", "symbols", [s["name"] for s in
          by_id.get(5, {}).get("result", [])] == ["add"],
          str(by_id.get(5))[:300])
    check("lsp", "formatting", "a: int" in json.dumps(
        by_id.get(6, {})), str(by_id.get(6))[:300])


def debugger(tmp):
    src = tmp / "dbg.nx"
    src.write_text("function add(a:int,b:int):int {\n"
                   "    return a + b;\n}\nprint(add(1, 2));\n")
    exe = tmp / "dbg_exe"
    r = run([SELF, "build", str(src), "-g", "-O0", "-o", str(exe)],
            timeout=180)
    check("debugger", "build-g", r.returncode == 0, r.stderr[:300])
    out = run([str(exe)]) if r.returncode == 0 else None
    check("debugger", "run-g", out is not None
          and out.stdout.strip() == "3", "")
    if shutil.which("readelf"):
        r = run(["readelf", "-S", str(exe)])
        check("debugger", "dwarf-sections",
              ".debug_info" in r.stdout and ".debug_line" in r.stdout,
              r.stdout[:500])
    else:
        skip("debugger", "dwarf-sections", "no readelf")
    r = run([SELF, "ir", str(src), "-g"])
    check("debugger", "ir-dicompileunit",
          "DICompileUnit" in r.stdout, r.stdout[:300])
    if shutil.which("gdb") or shutil.which("lldb"):
        skip("debugger", "interactive", "present but not driven here")
    else:
        skip("debugger", "interactive",
             "no gdb/lldb on host; DWARF presence only")


def transpiler_safety_wcet(tmp):
    c = tmp / "prog.c"
    c.write_text("#include <stdio.h>\n"
                 "int fib(int n){ if(n<2) return n;\n"
                 "  return fib(n-1)+fib(n-2); }\n"
                 "int main(void){ printf(\"%d\\n\", fib(15));"
                 " return 0; }\n")
    out_nx = tmp / "prog.nx"
    report = tmp / "report.json"
    r = run([sys.executable, str(ROOT / "tools/c2nix.py"), str(c),
             "-o", str(out_nx), "--report", str(report)])
    check("transpiler", "c2nix", r.returncode == 0
          and out_nx.is_file() and report.is_file(),
          r.stderr[:300])
    if out_nx.is_file():
        text = out_nx.read_text()
        check("transpiler", "unsafe-banner",
              "UNSAFE" in text[:500], text[:300])
        exe = tmp / "prog_exe"
        r = run([SELF, "build", str(out_nx), "-o", str(exe)],
                timeout=180)
        out = run([str(exe)]) if r.returncode == 0 else None
        check("transpiler", "run-matches-c",
              out is not None and out.stdout.strip() == "610",
              r.stderr[:300])
    bad = tmp / "bad.c"
    bad.write_text("int main(void){ goto x; x: return 0; }\n")
    r = run([sys.executable, str(ROOT / "tools/c2nix.py"), str(bad),
             "-o", str(tmp / "bad.nx")])
    check("transpiler", "unsupported-rejected",
          r.returncode == 2 and not (tmp / "bad.nx").exists(),
          f"rc={r.returncode} {r.stderr[:200]}")
    # safety
    safe = tmp / "safe.nx"
    safe.write_text("function f(x:int):int { return x; }\n"
                    "print(f(1));\n")
    r = run([sys.executable, str(ROOT / "tools/safety_profile.py"),
             str(safe)])
    check("safety", "clean", "safety:" in r.stdout
          and "Traceback" not in r.stderr,
          r.stdout[:300] + r.stderr[:200])
    r = run([sys.executable, str(ROOT / "tools/safety_profile.py"),
             "--json", str(safe)])
    try:
        ok = "schema" in json.loads(r.stdout)
    except ValueError:
        ok = False
    check("safety", "json", ok, r.stdout[:300])
    r = run([sys.executable, str(ROOT / "tools/safety_profile.py"),
             "/nonexistent.nx"])
    check("safety", "missing-clean", r.returncode == 2
          and "Traceback" not in r.stderr, r.stderr[:200])
    # wcet
    bounded = tmp / "bounded.nx"
    bounded.write_text(
        "function f(x:int):int {\n    let y:int = x + 1;\n"
        "    return y;\n}\nprint(f(1));\n")
    r = run([sys.executable, str(ROOT / "tools/wcet.py"),
             "--json", str(bounded)])
    try:
        data = json.loads(r.stdout)
        ok = data["schema"] == "nix-wcet/1" \
            and data["model"]["kind"] == "estimate"
    except (ValueError, KeyError):
        ok = False
    check("wcet", "json-estimate-labelled", ok, r.stdout[:300])
    r = run([sys.executable, str(ROOT / "tools/wcet.py"),
             "/nonexistent.nx"])
    check("wcet", "missing-clean", r.returncode != 0
          and "Traceback" not in r.stderr, r.stderr[:200])


# ---------------------------------------------------------- targets
def magic(path):
    return Path(path).read_bytes()[:4] if Path(path).is_file() else b""


def targets(tmp):
    hello = tmp / "hello.nx"
    hello.write_text("print(42);\n")
    obj_expect = {
        "x86_64": b"\x7fELF", "aarch64": b"\x7fELF",
        "armv7": b"\x7fELF", "riscv64": b"\x7fELF",
        "windows": None, "macos": b"\xcf\xfa\xed\xfe",
        "macos-arm64": b"\xcf\xfa\xed\xfe",
        "wasm32": b"\x00asm",
    }
    for target, want in obj_expect.items():
        out = tmp / f"hello.{target}.o"
        r = run([SELF, "obj", str(hello), "--target", target,
                 "-o", str(out)], timeout=180)
        ok = r.returncode == 0 and out.is_file() \
            and (want is None or magic(out) == want)
        if target == "windows" and out.is_file():
            ok = ok and b".text" in out.read_bytes()[:512]
        check("targets", f"obj-{target}", ok,
              f"rc={r.returncode} {r.stderr[:200]}")
    for target, fw in (("avr", "embedded/firmware_avr.nx"),
                       ("msp430", "embedded/firmware_msp430.nx"),
                       ("cortex-m", "embedded/firmware_cortexm.nx")):
        out = tmp / f"fw.{target}.o"
        r = run([SELF, "obj", fw, "--freestanding",
                 "--target", target, "-o", str(out)], timeout=180)
        check("targets", f"freestanding-{target}",
              r.returncode == 0 and magic(out) == b"\x7fELF",
              f"rc={r.returncode} {r.stderr[:200]}")
        # hosted hello must be rejected for these targets
        r = run([SELF, "obj", str(hello), "--target", target,
                 "-o", str(tmp / "nope.o")])
        check("targets", f"hosted-rejected-{target}",
              r.returncode != 0, f"rc={r.returncode}")
    exe_expect = {
        "windows": b"MZ", "macos": b"\xcf\xfa\xed\xfe",
        "macos-arm64": b"\xcf\xfa\xed\xfe",
        "wasm32": b"\x00asm", "aarch64": b"\x7fELF",
    }
    for target, want in exe_expect.items():
        out = tmp / f"hello.{target}.bin"
        r = run([SELF, "build", str(hello), "--target", target,
                 "-o", str(out)], timeout=180)
        check("targets", f"build-{target}",
              r.returncode == 0 and magic(out)[:len(want)] == want,
              f"rc={r.returncode} {r.stderr[:200]}")
    skip("targets", "windows-native-run",
         "native Windows execution owed (magic only here; "
         "Wine run lives in tests/abi.py when provisioned)")
    skip("targets", "macos-native-run",
         "native macOS execution owed (magic only here)")
    # wasm under Node WASI
    wasm = tmp / "hello.wasm32.bin"
    node = shutil.which("node")
    if node and wasm.is_file():
        r = run([node, "--no-warnings",
                 str(ROOT / "projects/wasm-demo/run.mjs"),
                 str(wasm)], timeout=60)
        check("targets", "wasm-node-wasi",
              r.returncode == 0 and r.stdout.strip() == "42",
              f"rc={r.returncode} {r.stdout[:200]} {r.stderr[:200]}")
    else:
        skip("targets", "wasm-node-wasi", "no node")
    # wasm in a real headless browser via the demo shim
    chrome = os.environ.get("CHROME_HEADLESS") or shutil.which(
        "chrome-headless-shell") or str(
        Path.home() / "workspace/tools/"
        "chrome-headless-shell-linux64/chrome-headless-shell")
    if wasm.is_file() and Path(chrome).is_file():
        page = tmp / "wasm.html"
        (tmp / "wasi-shim.js").write_text(
            (ROOT / "projects/wasm-demo/wasi-shim.js").read_text())
        page.write_text(
            "<!doctype html><body><div id=out>pending</div>"
            "<script type=module>\n"
            "import { createWasiHost } from './wasi-shim.js';\n"
            "try {\n"
            "  const buf = await (await fetch('hello.wasm32.bin'))"
            ".arrayBuffer();\n"
            "  const lines = [];\n"
            "  const host = createWasiHost({args: ['hello'],"
            " onStdout: t => lines.push(t),"
            " onStderr: t => lines.push('ERR:' + t)});\n"
            "  const {instance} = await WebAssembly.instantiate("
            "buf, {wasi_snapshot_preview1: host.imports});\n"
            "  const code = host.start(instance);\n"
            "  document.getElementById('out').textContent ="
            " 'WASMOUT:' + lines.join('') + ':EXIT' + code;\n"
            "} catch (e) { document.getElementById('out')"
            ".textContent = 'FETCHERR ' + e; }\n"
            "</script></body>")
        # file:// fetch of wasm is blocked; serve over loopback
        import http.server
        import threading
        handler = http.server.SimpleHTTPRequestHandler
        server = http.server.HTTPServer(
            ("127.0.0.1", 0),
            lambda *a, **k: handler(*a, directory=str(tmp), **k))
        thread = threading.Thread(target=server.serve_forever,
                                  daemon=True)
        thread.start()
        try:
            r = run([chrome, "--headless", "--disable-gpu",
                     "--no-sandbox", "--virtual-time-budget=15000",
                     "--dump-dom",
                     f"http://127.0.0.1:{server.server_port}/wasm.html"],
                    timeout=90)
            check("targets", "wasm-browser-chrome",
                  "WASMOUT:42" in r.stdout and "EXIT0" in r.stdout,
                  (r.stdout + r.stderr)[:500])
        finally:
            server.shutdown()
    else:
        skip("targets", "wasm-browser-chrome",
             "no headless chrome present")


def main():
    with tempfile.TemporaryDirectory() as td:
        tmp = Path(td)
        dedup(tmp)
        nx_project(tmp)
        nx_tools(tmp)
        effects_derive(tmp)
        lsp(tmp)
        debugger(tmp)
        transpiler_safety_wcet(tmp)
        targets(tmp)
    print()
    for area in sorted(areas):
        p, f, s = areas[area]
        print(f"{area}: pass={p} fail={f} skip={s}")
    print(f"item28e: {checks - len(failures)}/{checks} checks, "
          f"{len(failures)} failures, {len(skips)} skips")
    for s in skips:
        print("SKIP", s)
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
