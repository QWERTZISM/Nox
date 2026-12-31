#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Item 11 inferred effects: analyzer, CLI and L012 lint.

Standalone: python3 tests/effects_item11.py
Covers pure/direct/transitive inference, closures, generics,
methods, extern/unsafe top, unknown top, recursion fixpoint,
Result error sets, seed patterns, CLI text/JSON/--warn-hidden/
--strict, and lint L012 configurability (default off, warn,
error, environment).  No syntax change is involved anywhere.
"""
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
from tooling.effects import (ALL_EFFECTS, analyze_sources,  # noqa: E402
                             analyze_text)
from tooling.lint import lint_text  # noqa: E402

checks = 0
failures = []


def check(name, ok, detail=""):
    global checks
    checks += 1
    if not ok:
        failures.append(f"{name}: {detail}")


def fn(report, name):
    for entry in report["functions"]:
        if entry["name"] == name:
            return entry
    raise AssertionError(f"no unit {name!r} in "
                         f"{[f['name'] for f in report['functions']]}")


def effects_of(src, name):
    return fn(analyze_text(src, "t.nx"), name)


ALL = sorted(ALL_EFFECTS)

# ------------------------------------------------------------- pure
src = """
function add(a:int, b:int):int { return a + b; }
function twice_add(a:int):int { return add(a, a); }
"""
r = analyze_text(src, "t.nx")
check("pure fn no effects", fn(r, "add")["effects"] == []
      and not fn(r, "add")["unknown"], str(fn(r, "add")))
check("pure caller stays pure", fn(r, "twice_add")["effects"] == []
      and fn(r, "twice_add")["direct_effects"] == [],
      str(fn(r, "twice_add")))
check("pure errors empty", fn(r, "add")["errors"] == [])
check("no toplevel for decl-only file",
      all(f["kind"] != "toplevel" for f in r["functions"]),
      str([f["name"] for f in r["functions"]]))
check("no warnings for pure", r["warnings"] == [], str(r["warnings"]))

# ---------------------------------------------------------- direct fs
src = """
function load_config():int { return read_file("cfg"); }
function store_config(v:int):int { return write_file("cfg", v); }
"""
r = analyze_text(src, "t.nx")
check("direct fs", fn(r, "load_config")["direct_effects"] == ["fs"]
      and fn(r, "load_config")["effects"] == ["fs"]
      and not fn(r, "load_config")["unknown"],
      str(fn(r, "load_config")))
check("direct fs write", fn(r, "store_config")["effects"] == ["fs"])
check("direct evident effect not hidden",
      fn(r, "load_config")["hidden_effects"] == []
      and r["warnings"] == [], str(r["warnings"]))

# ------------------------------------------------------- seed patterns
src = """
function a():int { return time_now(); }
function b():int { return http_get("https://example.invalid"); }
function c():int { return getenv("HOME"); }
function d():int { return random_below(10); }
function e():int { return process_run(); }
function f():void { print(1); }
function g():int { return http_parse_request("GET /"); }
function h():int { return socket_connect("host", 80); }
function i():int { return env_get("PATH"); }
function j():int { sleep(1); return clock_now(); }
"""
r = analyze_text(src, "t.nx")
for name, want in [("a", ["clock"]), ("b", ["network"]),
                   ("c", ["env"]), ("d", ["random"]),
                   ("e", ["process"]), ("f", ["io"]),
                   ("g", []), ("h", ["network"]), ("i", ["env"]),
                   ("j", ["clock"])]:
    check(f"seed {name}={want}", fn(r, name)["effects"] == want
          and not fn(r, name)["unknown"], str(fn(r, name)))

# --------------------------------------------------------- transitive
src = """
function inner():int { return read_file("x"); }
function middle():int { return inner(); }
function outer():int { return middle() + 1; }
"""
r = analyze_text(src, "t.nx")
check("transitive helper", fn(r, "outer")["direct_effects"] == []
      and fn(r, "outer")["effects"] == ["fs"]
      and fn(r, "middle")["effects"] == ["fs"], str(fn(r, "outer")))
check("transitive effect is hidden",
      fn(r, "outer")["hidden_effects"] == ["fs"]
      and any(w["code"] == "L012" and "'outer'" in w["message"]
              for w in r["warnings"]), str(r["warnings"]))

# ------------------------------------------------------------ closure
src = """
function make(x:int):int {
    let f = closure [copy x:int] (y:int):int {
        print(y);
        return y + x;
    };
    return f(1);
}
function pass_it():int {
    let g = closure (y:int):int { return read_file("x") + y; };
    return invoke(g, 2);
}
"""
r = analyze_text(src, "t.nx")
closures = [f for f in r["functions"] if f["kind"] == "closure"]
check("closure units reported", len(closures) == 2,
      str([f["name"] for f in r["functions"]]))
check("closure body direct io",
      any(c["direct_effects"] == ["io"] for c in closures),
      str(closures))
check("closure effects attributed to enclosing",
      fn(r, "make")["effects"] == ["io"]
      and fn(r, "make")["direct_effects"] == []
      and not fn(r, "make")["unknown"], str(fn(r, "make")))
check("bound closure call resolves (invoke)",
      fn(r, "pass_it")["effects"] == ["fs"]
      and not fn(r, "pass_it")["unknown"], str(fn(r, "pass_it")))

# ------------------------------------------------------------ generic
src = """
function identity<T>(v:T):T { return v; }
function wrap<T>(v:T):T { print(v); return v; }
function use_them():int {
    return identity<int>(3) + wrap<int>(4);
}
"""
r = analyze_text(src, "t.nx")
check("generic pure fn", fn(r, "identity")["generic"]
      and fn(r, "identity")["type_params"] == ["T"]
      and fn(r, "identity")["effects"] == [],
      str(fn(r, "identity")))
check("generic effectful fn", fn(r, "wrap")["effects"] == ["io"])
check("generic calls resolve, not unknown",
      fn(r, "use_them")["effects"] == ["io"]
      and not fn(r, "use_them")["unknown"], str(fn(r, "use_them")))

# ------------------------------------------------------------- method
src = """
class Store {
    public let base:int;
    public constructor(b:int) { self.base = b; }
    public function load():int { return read_file("x"); }
    public function get():int { return self.load(); }
}
function use_store():int {
    let s = Store(1);
    return s.get();
}
"""
r = analyze_text(src, "t.nx")
check("method direct fs", fn(r, "Store.load")["kind"] == "method"
      and fn(r, "Store.load")["direct_effects"] == ["fs"],
      str(fn(r, "Store.load")))
check("method self-call transitive",
      fn(r, "Store.get")["effects"] == ["fs"]
      and fn(r, "Store.get")["hidden_effects"] == ["fs"],
      str(fn(r, "Store.get")))
check("constructor pure, ctor call resolves",
      fn(r, "Store.constructor")["effects"] == []
      and fn(r, "use_store")["effects"] == ["fs"]
      and not fn(r, "use_store")["unknown"],
      str(fn(r, "use_store")))

# ------------------------------------------------------ extern/unsafe
src = """
extern function c_thing(x:int):int;
function call_it():int { unsafe { return c_thing(1); } }
function poke():void { unsafe { print(1); } }
"""
r = analyze_text(src, "t.nx")
check("extern decl is top, known",
      fn(r, "c_thing")["kind"] == "extern"
      and fn(r, "c_thing")["effects"] == ALL
      and not fn(r, "c_thing")["unknown"], str(fn(r, "c_thing")))
check("extern call is top, known",
      fn(r, "call_it")["effects"] == ALL
      and "unsafe" in fn(r, "call_it")["direct_effects"]
      and "ffi" in fn(r, "call_it")["direct_effects"]
      and not fn(r, "call_it")["unknown"], str(fn(r, "call_it")))
check("unsafe block alone is top, known",
      fn(r, "poke")["effects"] == ALL
      and not fn(r, "poke")["unknown"], str(fn(r, "poke")))

# ------------------------------------------------------------- unknown
src = """
function mystery_user():int { return frobnicate(1); }
function outer_unknown():int { return mystery_user(); }
function callback_user(cb:int):int { return cb(1); }
function method_user(s:int):int { return s.frobnicate(); }
function pure_method(s:int):int { return s.to_string(); }
"""
r = analyze_text(src, "t.nx")
check("unknown callee is top + unknown flag",
      fn(r, "mystery_user")["effects"] == ALL
      and fn(r, "mystery_user")["unknown"]
      and fn(r, "mystery_user")["direct_unknown"],
      str(fn(r, "mystery_user")))
check("unknown propagates transitively",
      fn(r, "outer_unknown")["effects"] == ALL
      and fn(r, "outer_unknown")["unknown"]
      and not fn(r, "outer_unknown")["direct_unknown"],
      str(fn(r, "outer_unknown")))
check("call through parameter is unknown top",
      fn(r, "callback_user")["unknown"]
      and fn(r, "callback_user")["effects"] == ALL)
check("unknown method is unknown top",
      fn(r, "method_user")["unknown"]
      and fn(r, "method_user")["effects"] == ALL)
check("known pure method stays pure",
      fn(r, "pure_method")["effects"] == []
      and not fn(r, "pure_method")["unknown"],
      str(fn(r, "pure_method")))

# ----------------------------------------------------------- recursion
src = """
function walk(n:int):int {
    if n <= 0 { return read_file("x"); }
    return walk(n - 1);
}
function ping(n:int):int {
    if n <= 0 { return 0; }
    return pong(n - 1);
}
function pong(n:int):int {
    print(n);
    return ping(n - 1);
}
"""
r = analyze_text(src, "t.nx")
check("self-recursion fixpoint", fn(r, "walk")["effects"] == ["fs"]
      and not fn(r, "walk")["unknown"], str(fn(r, "walk")))
check("mutual recursion fixpoint",
      fn(r, "ping")["effects"] == ["io"]
      and fn(r, "pong")["effects"] == ["io"],
      str(fn(r, "ping")))

# ----------------------------------------------------------- error set
src = """
struct IoError { code:int; }
struct ParseError { code:int; }
function helper():Result<int,IoError> {
    return Result<int,IoError>.err(IoError(2));
}
function caller():Result<int,ParseError> {
    let r = helper();
    if r.is_err() { return Result<int,ParseError>.err(ParseError(1)); }
    return Result<int,ParseError>.ok(1);
}
function nested():Result<Vector<int>,string> {
    return Result<Vector<int>,string>.ok(Vector<int>());
}
"""
r = analyze_text(src, "t.nx")
check("error set from signature + err construction",
      fn(r, "helper")["direct_errors"] == ["IoError"]
      and fn(r, "helper")["errors"] == ["IoError"],
      str(fn(r, "helper")))
check("error set transitive union",
      fn(r, "caller")["direct_errors"] == ["ParseError"]
      and fn(r, "caller")["errors"] == ["IoError", "ParseError"],
      str(fn(r, "caller")))
check("nested generic error type",
      fn(r, "nested")["errors"] == ["string"], str(fn(r, "nested")))
check("Result ok/err/is_err are pure",
      fn(r, "caller")["effects"] == []
      and not fn(r, "caller")["unknown"], str(fn(r, "caller")))

# ------------------------------------------------------------ toplevel
src = """
function helper():int { return read_file("x"); }
print(1);
let v = helper();
print(v);
"""
r = analyze_text(src, "t.nx")
check("toplevel unit with direct + transitive",
      fn(r, "<toplevel>")["kind"] == "toplevel"
      and fn(r, "<toplevel>")["direct_effects"] == ["io"]
      and fn(r, "<toplevel>")["effects"] == ["fs", "io"],
      str(fn(r, "<toplevel>")))

# ------------------------------------------------- pure-sounding names
src = """
function get_config():int { return read_file("cfg"); }
function compute_hash():int { return random_below(100); }
function load_config():int { return read_file("cfg"); }
"""
r = analyze_text(src, "t.nx")
check("pure-sounding direct effect is hidden",
      fn(r, "get_config")["hidden_effects"] == ["fs"]
      and fn(r, "compute_hash")["hidden_effects"] == ["random"],
      str(r["warnings"]))
check("effect-suggesting name not hidden",
      fn(r, "load_config")["hidden_effects"] == [])

# ------------------------------------------------------------ multi-file
r = analyze_sources([
    ("a.nx", "function helper():int { return read_file(\"x\"); }\n"),
    ("b.nx", "function main_fn():int { return helper(); }\n"),
])
check("cross-file call resolves when analyzed together",
      fn(r, "main_fn")["effects"] == ["fs"]
      and not fn(r, "main_fn")["unknown"], str(fn(r, "main_fn")))
check("report schema + files",
      r["schema"] == "nix-effects/1"
      and r["files"] == ["a.nx", "b.nx"])

# ------------------------------------------------------------------ CLI
TOOL = [sys.executable, str(ROOT / "tools" / "nix_tool.py")]
with tempfile.TemporaryDirectory() as tmp:
    tmp = Path(tmp)
    (tmp / "app.nx").write_text(
        "function inner():int { return read_file(\"x\"); }\n"
        "function outer():int { return inner(); }\n"
        "function pure_fn(a:int):int { return a + 1; }\n")
    (tmp / "pure.nx").write_text(
        "function add(a:int, b:int):int { return a + b; }\n")
    proc = subprocess.run(TOOL + ["effects", str(tmp / "app.nx")],
                          capture_output=True, text=True)
    check("CLI text exit 0", proc.returncode == 0, proc.stderr)
    check("CLI text rows sorted effects",
          "outer (function) effects=[fs] direct=[] "
          "errors=[] unknown=false" in proc.stdout
          and "pure_fn (function) effects=[] direct=[]" in proc.stdout,
          proc.stdout)
    proc = subprocess.run(
        TOOL + ["effects", "--json", str(tmp / "app.nx")],
        capture_output=True, text=True)
    try:
        report = json.loads(proc.stdout)
    except ValueError:
        report = {}
    check("CLI json schema", proc.returncode == 0
          and report.get("schema") == "nix-effects/1",
          proc.stdout + proc.stderr)
    outer = fn(report, "outer") if report else {}
    check("CLI json outer row",
          outer.get("effects") == ["fs"]
          and outer.get("direct_effects") == []
          and outer.get("transitive_effects") == ["fs"]
          and outer.get("hidden_effects") == ["fs"]
          and outer.get("unknown") is False, str(outer))
    check("CLI json warnings carry L012",
          any(w["code"] == "L012" for w in report.get("warnings", [])),
          str(report.get("warnings")))
    proc = subprocess.run(
        TOOL + ["effects", "--warn-hidden", str(tmp / "app.nx")],
        capture_output=True, text=True)
    check("CLI --warn-hidden warns, exit 0",
          proc.returncode == 0 and "L012" in proc.stderr
          and "hidden effect" in proc.stderr,
          proc.stdout + proc.stderr)
    proc = subprocess.run(
        TOOL + ["effects", "--strict", str(tmp / "app.nx")],
        capture_output=True, text=True)
    check("CLI --strict fails on hidden effect",
          proc.returncode == 1 and "L012" in proc.stderr,
          proc.stdout + proc.stderr)
    proc = subprocess.run(
        TOOL + ["effects", "--strict", str(tmp / "pure.nx")],
        capture_output=True, text=True)
    check("CLI --strict passes pure file", proc.returncode == 0,
          proc.stdout + proc.stderr)
    (tmp / "unknown.nx").write_text(
        "function f():int { return frobnicate(1); }\n")
    proc = subprocess.run(
        TOOL + ["effects", "--strict", str(tmp / "unknown.nx")],
        capture_output=True, text=True)
    check("CLI --strict fails on unknown callee",
          proc.returncode == 1, proc.stdout + proc.stderr)
    proc = subprocess.run(TOOL + ["effects", "--bogus",
                                  str(tmp / "pure.nx")],
                          capture_output=True, text=True)
    check("CLI unknown flag exit 2", proc.returncode == 2,
          proc.stdout + proc.stderr)
    proc = subprocess.run(TOOL + ["effects"], capture_output=True,
                          text=True)
    check("CLI no files exit 2", proc.returncode == 2,
          proc.stdout + proc.stderr)

# ----------------------------------------------------------------- lint
hidden_src = ("function inner():int { return read_file(\"x\"); }\n"
              "function outer():int { return inner(); }\n")
saved = os.environ.pop("NIX_EFFECTS_LINT", None)
try:
    codes = [f[2] for f in lint_text(hidden_src, "t.nx")]
    check("lint L012 off by default", "L012" not in codes, str(codes))
    found = [f for f in lint_text(hidden_src, "t.nx", effects="warn")
             if f[2] == "L012"]
    check("lint L012 warn when enabled",
          len(found) == 1 and found[0][3] == "warning"
          and found[0][0] == 2 and "fs" in found[0][4], str(found))
    found = [f for f in lint_text(hidden_src, "t.nx", effects="error")
             if f[2] == "L012"]
    check("lint L012 error only when configured",
          len(found) == 1 and found[0][3] == "error", str(found))
    found = [f for f in lint_text(hidden_src, "t.nx", effects=True)
             if f[2] == "L012"]
    check("lint effects=True means warn",
          len(found) == 1 and found[0][3] == "warning", str(found))
    os.environ["NIX_EFFECTS_LINT"] = "warn"
    found = [f for f in lint_text(hidden_src, "t.nx") if f[2] == "L012"]
    check("lint NIX_EFFECTS_LINT=warn enables",
          len(found) == 1 and found[0][3] == "warning", str(found))
    found = [f for f in lint_text(hidden_src, "t.nx", effects="off")
             if f[2] == "L012"]
    check("lint parameter overrides environment", found == [],
          str(found))
    os.environ["NIX_EFFECTS_LINT"] = "error"
    found = [f for f in lint_text(hidden_src, "t.nx") if f[2] == "L012"]
    check("lint NIX_EFFECTS_LINT=error",
          len(found) == 1 and found[0][3] == "error", str(found))
    del os.environ["NIX_EFFECTS_LINT"]
    clean = "function add(a:int, b:int):int { return a + b; }\n"
    check("lint clean source with effects on",
          lint_text(clean, "t.nx", effects="warn") == [],
          str(lint_text(clean, "t.nx", effects="warn")))
    try:
        lint_text(clean, "t.nx", effects="bogus")
        bogus_ok = False
    except ValueError:
        bogus_ok = True
    check("lint invalid effects mode rejected", bogus_ok)
    # CLI lint honors the environment and its exit code.
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "app.nx"
        path.write_text(hidden_src)
        env = dict(os.environ)
        env.pop("NIX_EFFECTS_LINT", None)
        proc = subprocess.run(TOOL + ["lint", str(path)],
                              capture_output=True, text=True, env=env)
        check("CLI lint default: no L012, exit 0",
              proc.returncode == 0 and "L012" not in proc.stdout,
              proc.stdout + proc.stderr)
        env["NIX_EFFECTS_LINT"] = "warn"
        proc = subprocess.run(TOOL + ["lint", str(path)],
                              capture_output=True, text=True, env=env)
        check("CLI lint NIX_EFFECTS_LINT=warn: L012 warning, exit 1",
              proc.returncode == 1 and "warning[L012]" in proc.stdout,
              proc.stdout + proc.stderr)
        env["NIX_EFFECTS_LINT"] = "error"
        proc = subprocess.run(TOOL + ["lint", str(path)],
                              capture_output=True, text=True, env=env)
        check("CLI lint NIX_EFFECTS_LINT=error: L012 error, exit 1",
              proc.returncode == 1 and "error[L012]" in proc.stdout,
              proc.stdout + proc.stderr)
finally:
    os.environ.pop("NIX_EFFECTS_LINT", None)
    if saved is not None:
        os.environ["NIX_EFFECTS_LINT"] = saved

print(f"effects_item11: {checks - len(failures)}/{checks} checks passed")
for failure in failures:
    print(f"FAIL {failure}")
sys.exit(1 if failures else 0)
