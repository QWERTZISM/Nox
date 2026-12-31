#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Must-use Result (0.122, SEMANTICS S6.24).

A fallible call returning Result<T,E> (std/outcome.nx) must not
be silently discarded as a bare expression statement: the
frontend rejects it and names the legal fates -- bind and check
(is_ok/is_err/unwrap), return/propagate, or discard explicitly
with let _ = ...; (let _name = ...; is the established explicit
form). This covers free, method, static, generic and closure
calls, defer, transfer-out methods (pop/take) and literal
statements that would destroy a Result unchecked
([fallible()];, [fallible()].pop();, [fallible()].length();),
while a checked literal chain ([fallible()].pop().is_err();)
stays legal. Bare discard was already rejected before 0.122 as a
move-only resource result; S6.24 makes the rule intentional
with a Result-specific diagnostic and closes the literal path,
which previously compiled. Frontend-only: the C seed has no
classes/storage collections, so Result is outside the seed
subset (S9) and the seed rejects the import.

Unused named bindings and parameters are also rejected
(0.122): let ignored = fallible(); and an unreferenced
Result parameter are compile errors at the declaration,
unless the name is _-prefixed (let _ignored = ...; and
function sink(_r: Result<...>) are the explicit discard
forms, alongside let _ = ...;). Any reference counts as
use -- check, return, transfer, closure capture, drop or
assignment, including in a conditional arm -- so only a
never-referenced binding is rejected; overwriting a
Result before checking the first value is not caught.
Passing a Result to a function is an explicit transfer;
the callee then owns checking it (and must use it there).
"""
import shutil, subprocess, tempfile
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

def build(tmp, src, compiler=FRONTEND):
    p = tmp / "t.nx"; p.write_text(src)
    exe = tmp / "tbin"
    if exe.exists(): exe.unlink()
    r = subprocess.run([compiler, "build", str(p), "-O2", "-o", str(exe)],
                       capture_output=True, text=True, timeout=60, cwd=ROOT)
    return r, exe

def expect(tmp, name, src, stdout):
    r, exe = build(tmp, src)
    if r.returncode != 0:
        check(name, False, f"build rejected: {(r.stdout + r.stderr)[:300]}")
        return
    q = subprocess.run([str(exe)], capture_output=True, text=True, timeout=30)
    check(name, q.returncode == 0 and q.stdout == stdout,
          f"rc={q.returncode} out={q.stdout!r} err={q.stderr[:200]!r} want {stdout!r}")

def expect_reject(tmp, name, src, needle="Result must be used",
                  compiler=FRONTEND):
    r, _ = build(tmp, src, compiler=compiler)
    check(name, r.returncode != 0 and needle in (r.stdout + r.stderr),
          f"rc={r.returncode} out={(r.stdout + r.stderr)[:300]!r}")

PRELUDE = """import "std/outcome.nx";
import "std/vector.nx";
function fallible():Result<long long,int> {
    return Result<long long,int>.err(7);
}
function okval():Result<long long,int> {
    return Result<long long,int>.ok(42);
}
class Box {
    private let n:long long;
    public constructor() {self.n=0;}
    public function get():Result<long long,int> {
        return Result<long long,int>.err(3);
    }
    public static function make():Result<long long,int> {
        return Result<long long,int>.ok(1);
    }
}
"""

def main():
    with tempfile.TemporaryDirectory() as d:
        tmp = Path(d)
        shutil.copytree(ROOT / "std", tmp / "std",
                        ignore=shutil.ignore_patterns("*.o"))

        # Bare discard: every call form is a compile error.
        expect_reject(tmp, "bare free call", PRELUDE + "fallible();\n")
        expect_reject(tmp, "bare method call",
                      PRELUDE + "let b=Box();\nb.get();\n")
        expect_reject(tmp, "bare static call", PRELUDE + "Box.make();\n")
        expect_reject(tmp, "bare Result.ok",
                      PRELUDE + "Result<long long,int>.ok(5);\n")
        expect_reject(tmp, "bare generic call", PRELUDE + """
function gf<T>(x:T):Result<T,int> { return Result<T,int>.err(1); }
gf<long long>(5);
""")
        expect_reject(tmp, "bare call in generic body", PRELUDE + """
function gf<T>(x:T):Result<T,int> { return Result<T,int>.err(1); }
function use_it<T>(x:T):void { gf<T>(x); }
use_it<long long>(5);
""")
        expect_reject(tmp, "bare closure call", PRELUDE + """
let f=closure ():Result<long long,int> {
    return Result<long long,int>.err(1);
};
f();
""")
        expect_reject(tmp, "bare closure invoke", PRELUDE + """
let f=closure ():Result<long long,int> {
    return Result<long long,int>.err(1);
};
invoke(f);
""")
        expect_reject(tmp, "defer Result call",
                      PRELUDE + "defer fallible();\nprint(1);\n")
        expect_reject(tmp, "bare call in function", PRELUDE + """
function g():void { fallible(); }
g();
""")
        expect_reject(tmp, "bare call in block",
                      PRELUDE + "if true { fallible(); }\n")
        expect_reject(tmp, "move-only payload Result",
                      'import "std/string.nx";\n' + PRELUDE + """
function text_result():Result<String,int> {
    return Result<String,int>.err(1);
}
text_result();
""")
        # Transfer-out methods returning a Result.
        expect_reject(tmp, "vector pop discard", PRELUDE + """
let v=Vector<Result<long long,int>>();
v.push(fallible());
v.pop();
""")
        # HashMap.take returns Option<Result<...>>: still a
        # resource temporary, rejected (not silently dropped).
        expect_reject(tmp, "hashmap take discard",
                      'import "std/hashmap.nx";\n' + PRELUDE + """
let m=HashMap<string,Result<long long,int>>();
m.put("k",fallible());
m.take("k");
""", needle="resource result needs a direct binding or return")
        expect_reject(tmp, "option take discard", PRELUDE + """
let o=some<Result<long long,int>>(fallible());
o.take();
""")
        # Literal statements destroying a Result unchecked.
        expect_reject(tmp, "literal element discard",
                      PRELUDE + "[fallible()];\n")
        expect_reject(tmp, "nested literal discard",
                      PRELUDE + "[[fallible()]];\n")
        expect_reject(tmp, "literal pop discard",
                      PRELUDE + "[fallible()].pop();\n")
        expect_reject(tmp, "literal length discard",
                      PRELUDE + "[fallible()].length();\n")
        # The diagnostic names the explicit discard form.
        expect_reject(tmp, "diagnostic guidance", PRELUDE + "fallible();\n",
                      needle="let _ =")

        # Checked, propagated, stored and explicitly discarded
        # forms compile and run; top level needs no main().
        expect(tmp, "checked is_err", PRELUDE + """
let r=fallible();
if r.is_err() { print(r.unwrap_err()); }
""", "7\n")
        expect(tmp, "checked unwrap", PRELUDE + """
let r=okval();
print(r.unwrap());
""", "42\n")
        expect(tmp, "propagate return", PRELUDE + """
function g():Result<long long,int> { return fallible(); }
let r=g();
print(r.unwrap_err());
""", "7\n")
        expect(tmp, "explicit discard let _",
               PRELUDE + "let _=fallible();\nprint(\"ok\");\n", "ok\n")
        expect(tmp, "explicit discard let _name",
               PRELUDE + "let _ignored=fallible();\nprint(\"ok\");\n", "ok\n")
        expect(tmp, "explicit discard method", PRELUDE + """
let b=Box();
let _=b.get();
print("ok");
""", "ok\n")
        expect(tmp, "argument transfer checks in callee", PRELUDE + """
function sink(x:Result<long long,int>):void { print(x.unwrap_err()); }
sink(fallible());
""", "7\n")
        expect(tmp, "stored then checked", PRELUDE + """
let v=Vector<Result<long long,int>>();
v.push(fallible());
let r=v.pop();
print(r.unwrap_err());
""", "7\n")
        expect(tmp, "literal checked chain",
               PRELUDE + "[fallible()].pop().is_err();\nprint(\"ok\");\n",
               "ok\n")
        expect(tmp, "literal unwrap chain",
               PRELUDE + "[okval()].pop().unwrap();\nprint(\"ok\");\n",
               "ok\n")
        # Non-Result discards are unchanged.
        expect(tmp, "void and scalar discard unchanged", PRELUDE + """
function n():long long { return 1; }
function v():void { print(2); }
n();
v();
""", "2\n")
        expect(tmp, "copyable struct discard unchanged", PRELUDE + """
struct Pair { a:long long; b:long long; }
function make_pair():Pair { return Pair(1,2); }
make_pair();
print("ok");
""", "ok\n")
        expect(tmp, "literal scalar discard unchanged",
               PRELUDE + "[1,2,3].length();\nprint(\"ok\");\n", "ok\n")
        # Unused named bindings and parameters (0.122).
        expect_reject(tmp, "named unused binding",
                      PRELUDE + "let ignored=fallible();\nprint(1);\n",
                      needle="binding `ignored` is never used")
        expect_reject(tmp, "unused binding in block",
                      PRELUDE + "if true { let r=fallible(); }\nprint(1);\n",
                      needle="binding `r` is never used")
        expect_reject(tmp, "unused binding in loop body",
                      PRELUDE + "for i in range(0,2) { let r=fallible(); print(i); }\n",
                      needle="binding `r` is never used")
        expect_reject(tmp, "unused parameter", PRELUDE + """
function sink(r:Result<long long,int>):void { print(1); }
sink(fallible());
""", needle="binding `r` is never used")
        expect_reject(tmp, "unused method parameter", PRELUDE + """
class Sink {
    private let n:long long;
    public constructor() {self.n=0;}
    public function take(r:Result<long long,int>):void { print(self.n); }
}
let s=Sink();
s.take(fallible());
""", needle="binding `r` is never used")
        expect_reject(tmp, "unused generic parameter", PRELUDE + """
function sink<T>(r:Result<T,int>):void { print(1); }
sink<long long>(fallible());
""", needle="binding `r` is never used")
        expect_reject(tmp, "unused closure parameter", PRELUDE + """
let f=closure (r:Result<long long,int>):void { print(1); };
f(fallible());
""", needle="binding `r` is never used")
        expect_reject(tmp, "shadowed outer unused", PRELUDE + """
let r=fallible();
if true { let r=okval(); print(r.unwrap()); }
""", needle="binding `r` is never used")
        expect_reject(tmp, "unused move binding", PRELUDE + """
let r=fallible();
let moved=move r;
print(1);
""", needle="binding `moved` is never used")
        # Underscore-prefixed names are the explicit discard.
        expect(tmp, "underscore parameter discard", PRELUDE + """
function sink(_r:Result<long long,int>):void { print(1); }
sink(fallible());
""", "1\n")
        # Any reference counts: conditional check, capture, drop.
        expect(tmp, "conditional use counts", PRELUDE + """
let r=fallible();
if false { print(r.unwrap_err()); }
print("ok");
""", "ok\n")
        expect(tmp, "closure capture use counts", PRELUDE + """
let r=fallible();
let f=closure [borrow r:Result<long long,int>] ():long long { return (long long)r.unwrap_err(); };
print(f());
""", "7\n")
        expect(tmp, "drop counts as reference", PRELUDE + """
let r=fallible();
drop(r);
print("ok");
""", "ok\n")
        # Frontend-only: the seed cannot compile Result at all.
        r, _ = build(tmp, PRELUDE + "let _=fallible();\nprint(1);\n",
                     compiler=SEED)
        check("seed rejects Result (S9)", r.returncode != 0,
              f"rc={r.returncode} out={(r.stdout + r.stderr)[:200]!r}")

    print(f"must_use_result: {checks} checks, {len(failures)} failures")
    for failure in failures:
        print("FAIL", failure)
    raise SystemExit(1 if failures else 0)

if __name__ == "__main__":
    main()
