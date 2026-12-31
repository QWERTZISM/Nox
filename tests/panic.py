#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Panic UX (0.80): reason/location/function message, exit 101,
NIX_BACKTRACE=0/1/full, panic/assert/unreachable statements,
hook, fiber task context, freestanding IR, seed parity.
Golden stderr with addresses/offsets normalized."""
import os, re, shutil, signal, subprocess, tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
FRONTEND = str(ROOT / "nxc-self")
SEED = str(ROOT / "nixc")
checks = 0
failures = []

def check(name, ok, detail=""):
    global checks
    checks += 1
    if not ok:
        failures.append(f"{name}: {detail}")

def normalize(text):
    text = re.sub(r"\(\+0x[0-9a-f]+\)", "(+0xADDR)", text)
    text = re.sub(r"\[0x[0-9a-f]+\]", "[ADDR]", text)
    return text

def build(tmp, src, compiler=FRONTEND, opt="-O2", extra=()):
    p = tmp / "t.nx"; p.write_text(src)
    exe = tmp / "tbin"
    if exe.exists(): exe.unlink()
    r = subprocess.run([compiler, "build", str(p), opt, *extra,
                        "-o", str(exe)],
                       capture_output=True, text=True, timeout=120,
                       cwd=ROOT)
    return r, exe

def run_exe(exe, env_extra=None):
    env = dict(os.environ)
    env.pop("NIX_BACKTRACE", None)
    if env_extra: env.update(env_extra)
    return subprocess.run([str(exe)], capture_output=True, text=True,
                          timeout=30, env=env)

def expect_panic(tmp, name, src, stderr, compiler=FRONTEND,
                 opt="-O2", stdout=""):
    r, exe = build(tmp, src, compiler=compiler, opt=opt)
    if r.returncode != 0:
        check(name, False, f"build rejected: {(r.stdout + r.stderr)[:400]}")
        return
    q = run_exe(exe, {"NIX_BACKTRACE": "0"})
    check(name, q.returncode == 101 and q.stdout == stdout
          and q.stderr == stderr,
          f"rc={q.returncode} out={q.stdout!r} err={q.stderr!r} "
          f"want err={stderr!r}")

def expect_out(tmp, name, src, stdout, compiler=FRONTEND):
    r, exe = build(tmp, src, compiler=compiler)
    if r.returncode != 0:
        check(name, False, f"build rejected: {(r.stdout + r.stderr)[:400]}")
        return
    q = run_exe(exe, {"NIX_BACKTRACE": "0"})
    check(name, q.returncode == 0 and q.stdout == stdout,
          f"rc={q.returncode} out={q.stdout!r} err={q.stderr!r}")

def expect_reject(tmp, name, src, needle, compiler=FRONTEND, extra=()):
    p = tmp / "t.nx"; p.write_text(src)
    r = subprocess.run([compiler, "check", str(p), *extra],
                       capture_output=True, text=True, timeout=120,
                       cwd=ROOT)
    check(name, r.returncode != 0 and needle in (r.stdout + r.stderr),
          f"rc={r.returncode} out={(r.stdout + r.stderr)[:300]!r}")

# (name, source, exact stderr with NIX_BACKTRACE=0) -- frontend
# and seed must agree byte for byte (f-strings are frontend-only).
PARITY = [
    ("overflow",
     "function boom(x:int):int {\n    return x+1;\n}\n"
     "print(boom(2147483647));\n",
     "panic: arithmetic overflow\n  at t.nx:2:5 in boom\n"),
    ("div0",
     "let z=0;\nprint(1/z);\n",
     "panic: division by zero\n  at t.nx:2:1 in main\n"),
    ("shift",
     "let n=64;\nprint(1<<n);\n",
     "panic: shift count out of range\n  at t.nx:2:1 in main\n"),
    ("cast",
     "let big:long long=300;\nprint((unsigned char)big);\n",
     "panic: cast out of range\n  at t.nx:2:1 in main\n"),
    ("index",
     "let a:int[3]=[1,2,3];\nlet i=5;\nprint(a[i]);\n",
     "panic: index out of bounds\n  at t.nx:3:1 in main\n"),
    ("panic msg",
     'panic("something broke");\n',
     "panic: explicit panic: something broke\n  at t.nx:1:1 in main\n"),
    ("panic bare",
     "panic();\n",
     "panic: explicit panic\n  at t.nx:1:1 in main\n"),
    ("assert msg",
     'function check(n:int):void {\n'
     '    assert(n>0, "n must be positive");\n}\ncheck(0-3);\n',
     "panic: assertion failed: n must be positive\n"
     "  at t.nx:2:5 in check\n"),
    ("assert bare",
     "assert(1>2);\n",
     "panic: assertion failed\n  at t.nx:1:1 in main\n"),
    ("unreachable msg",
     'unreachable("cannot happen");\n',
     "panic: unreachable code reached: cannot happen\n"
     "  at t.nx:1:1 in main\n"),
    ("unreachable bare",
     "unreachable();\n",
     "panic: unreachable code reached\n  at t.nx:1:1 in main\n"),
]

def main():
    with tempfile.TemporaryDirectory() as d:
        tmp = Path(d)
        shutil.copytree(ROOT / "std", tmp / "std",
                        ignore=shutil.ignore_patterns("*.o"))
        for name, src, stderr in PARITY:
            expect_panic(tmp, f"frontend {name}", src, stderr)
            expect_panic(tmp, f"seed {name}", src, stderr,
                         compiler=SEED)
        # -O0 keeps the same contract
        expect_panic(tmp, "overflow -O0", PARITY[0][1], PARITY[0][2],
                     opt="-O0")
        # f-string messages (frontend only)
        expect_panic(tmp, "panic f-string",
                     'let x=41;\npanic(f"value {x+1} broke");\n',
                     "panic: explicit panic: value 42 broke\n"
                     "  at t.nx:2:1 in main\n")
        expect_panic(tmp, "assert f-string",
                     'let x=7;\nassert(x<0, f"x is {x}");\n',
                     "panic: assertion failed: x is 7\n"
                     "  at t.nx:2:1 in main\n")
        expect_reject(tmp, "seed f-string panic",
                      'let x=41;\npanic(f"value {x}");\n',
                      "f-strings require the frontend", compiler=SEED)
        # assert message evaluated only on failure
        expect_out(tmp, "assert msg lazy ok", """
function msg():string { print("evaluated"); return "bad"; }
assert(1<2, msg());
print("done");
""", "done\n")
        expect_panic(tmp, "assert msg lazy fail", """
function msg():string { print("evaluated"); return "bad"; }
assert(1>2, msg());
""", "panic: assertion failed: bad\n  at t.nx:3:1 in main\n",
                     stdout="evaluated\n")
        expect_out(tmp, "assert true passes",
                   "assert(2>1);\nassert(2>1, \"unused\");\nprint(9);\n",
                   "9\n")
        # terminal statements satisfy missing return
        expect_panic(tmp, "panic as return",
                     "function f(x:int):int {\n"
                     "    if x>0 { return x; }\n"
                     "    panic(\"negative\");\n}\nprint(f(0-1));\n",
                     "panic: explicit panic: negative\n"
                     "  at t.nx:3:5 in f\n")
        # stdout is flushed, defers/destructors do not run
        expect_panic(tmp, "no unwinding", """
class Guard { public let id:int;
    public constructor(i:int) { self.id=i; }
    destructor() { print("dropped"); } }
function f():void {
    let g=Guard(1);
    defer print("deferred");
    print("before");
    panic("stop");
}
f();
""", "panic: explicit panic: stop\n  at t.nx:9:5 in f\n",
                     stdout="before\n")
        # backtrace modes
        dive = ("function dive(n:int):int {\n"
                "    if n==0 { panic(\"bottom\"); }\n"
                "    return dive(n-1)+1;\n}\nprint(dive(3));\n")
        r, exe = build(tmp, dive, opt="-O0")
        check("backtrace build", r.returncode == 0,
              (r.stdout + r.stderr)[:300])
        if r.returncode == 0:
            q = run_exe(exe)
            err = normalize(q.stderr)
            check("backtrace default",
                  q.returncode == 101
                  and err.startswith("panic: explicit panic: bottom\n")
                  and "stack backtrace:\n" in err
                  and "0: dive (+0xADDR)" in err
                  and "main (+0xADDR)" in err
                  and "nix.panic" not in err,
                  err)
            q = run_exe(exe, {"NIX_BACKTRACE": "1"})
            check("backtrace=1", "stack backtrace:\n" in q.stderr
                  and "dive" in q.stderr, q.stderr)
            q = run_exe(exe, {"NIX_BACKTRACE": "full"})
            err = normalize(q.stderr)
            check("backtrace=full",
                  "0: nix.panic (+0xADDR) [ADDR]" in err
                  and "dive (+0xADDR) [ADDR]" in err, err)
            q = run_exe(exe, {"NIX_BACKTRACE": "bogus"})
            check("backtrace invalid is short",
                  "stack backtrace:\n" in q.stderr
                  and "nix.panic" not in q.stderr, q.stderr)
            q = run_exe(exe, {"NIX_BACKTRACE": "0"})
            check("backtrace=0", "backtrace" not in q.stderr, q.stderr)
        # hook: called after the message, before exit 101
        expect_panic(tmp, "hook hosted", """
function nix_panic_handler(reason:string,file:string,line:long long,col:long long,func:string,msg:string):void {
    print(f"hook saw {reason} at {file}:{line} in {func}");
}
panic("hooked");
""", "panic: explicit panic: hooked\n  at t.nx:5:1 in main\n",
                     stdout="hook saw explicit panic at t.nx:5 in main\n")
        expect_reject(tmp, "hook wrong signature",
                      "function nix_panic_handler(x:int):void {}\n"
                      "panic();\n", "nix_panic_handler must be")
        # recursive panic in hook traps (documented double panic)
        r, exe = build(tmp, """
function nix_panic_handler(reason:string,file:string,line:long long,col:long long,func:string,msg:string):void {
    panic("again");
}
panic("first");
""")
        if r.returncode == 0:
            q = run_exe(exe, {"NIX_BACKTRACE": "0"})
            check("double panic traps",
                  q.returncode == -signal.SIGILL
                  and q.stderr.startswith("panic: explicit panic: first"),
                  f"rc={q.returncode} err={q.stderr!r}")
        else:
            check("double panic traps", False,
                  (r.stdout + r.stderr)[:300])
        # reserved names and defer/interrupt rejection
        for name, src, needle in [
            ("define panic", "function panic():void {}\n", "expected name"),
            ("define assert", "function assert(x:bool):void {}\n",
             "expected name"),
            ("let panic", "let panic=1;\n", "expected name"),
            ("extern panic", "extern function panic():void;\n",
             "expected name"),
            ("defer panic", "defer panic();\n", "defer of panic"),
            ("defer assert", "defer assert(true);\n", "defer of panic"),
            ("panic int msg", "panic(42);\n",
             "panic message must be string"),
            ("assert int cond", "assert(1);\n",
             "assert requires a bool"),
        ]:
            expect_reject(tmp, name, src, needle)
            seed_needle = {"expected name": "reserved name",
                           "panic message must be string":
                               "expected string",
                           "assert requires a bool":
                               "expected bool"}.get(needle, needle)
            expect_reject(tmp, f"seed {name}", src, seed_needle,
                          compiler=SEED)
        expect_reject(tmp, "interrupt panic",
                      "interrupt function h():void { panic(); }\n",
                      "interrupt handler",
                      extra=("--freestanding", "--target", "x86_64"))
        # freestanding IR: no hosted assumptions, weak default hook
        p = tmp / "t.nx"
        p.write_text("function f(x:int):int { return x+1; }\n")
        r = subprocess.run([FRONTEND, "ir", str(p), "--freestanding",
                            "--target", "aarch64"],
                           capture_output=True, text=True, timeout=60,
                           cwd=ROOT)
        check("freestanding panic IR",
              r.returncode == 0
              and "define weak void @nix_panic_handler"
                  in r.stdout
              and "@fprintf" not in r.stdout
              and "@getenv" not in r.stdout
              and "@backtrace" not in r.stdout
              and "call void @llvm.trap()" in r.stdout,
              r.stdout[-400:])
        p.write_text(
            "function nix_panic_handler(reason:string,file:string,"
            "line:long long,col:long long,func:string,msg:string)"
            ":void {}\n"
            "function f(x:int):int { return x+1; }\n")
        r = subprocess.run([FRONTEND, "ir", str(p), "--freestanding",
                            "--target", "aarch64"],
                           capture_output=True, text=True, timeout=60,
                           cwd=ROOT)
        check("freestanding defined hook IR",
              r.returncode == 0
              and "define void @nix_panic_handler" in r.stdout
              and "define weak void @nix_panic_handler"
                  not in r.stdout,
              r.stdout[-400:])
        # library mode: panic runtime links into a C program
        p.write_text("function boom(x:int):int { return x+1; }\n")
        obj = tmp / "lib.o"
        r = subprocess.run([FRONTEND, "lib", str(p), "-o", str(obj)],
                           capture_output=True, text=True, timeout=60,
                           cwd=ROOT)
        main_c = tmp / "main.c"
        main_c.write_text(
            "extern int mini_boom(int);\n"
            "int main(void){return mini_boom(2147483647);}\n")
        exe = tmp / "libbin"
        r2 = subprocess.run(["cc", str(main_c), str(obj), "-lm",
                             "-o", str(exe)],
                            capture_output=True, text=True, timeout=60)
        if r.returncode == 0 and r2.returncode == 0:
            q = run_exe(exe, {"NIX_BACKTRACE": "0"})
            check("library panic",
                  q.returncode == 101
                  and q.stderr == "panic: arithmetic overflow\n"
                                  "  at t.nx:1:28 in boom\n",
                  f"rc={q.returncode} err={q.stderr!r}")
        else:
            check("library panic", False,
                  (r.stdout + r.stderr + r2.stderr)[:400])
        # std helpers name the failure
        expect_panic(tmp, "option unwrap",
                     'import "std/option.nx";\n'
                     "let o=none<long long>();\nprint(o.unwrap());\n",
                     "panic: assertion failed: unwrap of empty Option\n"
                     "  at std/option.nx:40:9 in Option$g$v.unwrap\n")
        expect_panic(tmp, "result unwrap",
                     'import "std/outcome.nx";\n'
                     'let r=Result<long long,string>.err("no");\n'
                     "print(r.unwrap());\n",
                     "panic: assertion failed: unwrap of Err Result\n"
                     "  at std/outcome.nx:40:9 in Result$g$vs.unwrap\n")
        # fiber task context: id and name, process dies 101
        expect_panic(tmp, "task panic context",
                     'import "std/async.nx";\n'
                     "let runtime=AsyncRuntime();\n"
                     'let task=runtime.spawn_named("price-worker", '
                     "closure once ():void {\n"
                     '    panic("feed disconnected");\n});\n'
                     "print(runtime.run());\n",
                     "panic: explicit panic: feed disconnected\n"
                     "  at t.nx:4:5 in closure\n"
                     "  task: 0 (price-worker)\n")
        expect_panic(tmp, "unnamed task panic context",
                     'import "std/async.nx";\n'
                     "let runtime=AsyncRuntime();\n"
                     "let task=runtime.spawn(closure once ():void {\n"
                     "    let x:long long=9223372036854775807;\n"
                     "    print(x+1);\n});\n"
                     "print(runtime.run());\n",
                     "panic: arithmetic overflow\n"
                     "  at t.nx:5:5 in closure\n"
                     "  task: 0\n")

    for f in failures:
        print("FAIL", f)
    print(f"panic: {checks - len(failures)}/{checks} PASS")
    return 1 if failures else 0

if __name__ == "__main__":
    raise SystemExit(main())
