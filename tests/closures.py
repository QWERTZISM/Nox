#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Closures (0.77): named erased Fn/FnMut/FnOnce types, inferred
environment literals, explicit copy/move/borrow/borrow_mut/rec
captures, escape and aliasing diagnostics, generics, nesting,
recursion, heterogeneous storage and deterministic cleanup.
Frontend-only: the C seed rejects closure syntax (SEMANTICS S9).
"""
import os, shutil, signal, subprocess, tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
FRONTEND = os.environ.get("NXC", str(ROOT / "nxc-self"))
SEED = str(ROOT / "nixc")
checks = 0
failures = []

def check(name, ok, detail=""):
    global checks
    checks += 1
    if not ok:
        failures.append(f"{name}: {detail}")

def build(tmp, src, compiler=FRONTEND, opt="-O2", extra=()):
    p = tmp / "t.nx"; p.write_text(src)
    exe = tmp / "tbin"
    if exe.exists(): exe.unlink()
    r = subprocess.run([compiler, "build", str(p), opt, *extra, "-o", str(exe)],
                       capture_output=True, text=True, timeout=60, cwd=ROOT)
    return r, exe

def expect(tmp, name, src, stdout, opt="-O2"):
    r, exe = build(tmp, src, opt=opt)
    if r.returncode != 0:
        check(name, False, f"build rejected: {(r.stdout + r.stderr)[:400]}")
        return
    q = subprocess.run([str(exe)], capture_output=True, text=True, timeout=30)
    check(name, q.returncode == 0 and q.stdout == stdout,
          f"rc={q.returncode} out={q.stdout!r} err={q.stderr!r} want {stdout!r}")

def expect_reject(tmp, name, src, needle, compiler=FRONTEND):
    r, _ = build(tmp, src, compiler=compiler)
    check(name, r.returncode != 0 and needle in (r.stdout + r.stderr),
          f"rc={r.returncode} out={(r.stdout + r.stderr)[:400]!r}")

TICKET = """
class Ticket { public let id:int; public constructor(i:int){self.id=i;}
    destructor(){print("drop ticket",self.id);} }
"""

def main():
    with tempfile.TemporaryDirectory() as d:
        tmp = Path(d)
        shutil.copytree(ROOT / "std", tmp / "std",
                        ignore=shutil.ignore_patterns("*.o"))

        # ---- inferred literals: copy capture, direct + invoke ----
        expect(tmp, "inferred copy", """
let base:int=40;
let f=closure [copy base:int] (x:int):int { return x+base; };
print(f(2)); print(invoke(f,1)); print(f.call(0));
base=1; print(f(2));
""", "42\n41\n40\n42\n")
        expect(tmp, "inferred no captures", """
let f=closure (x:int):int { return x*3; };
print(f(14));
let g=closure mut ():int { return 7; };
print(g());
""", "42\n7\n")
        expect(tmp, "inferred mut counter", """
let n:int=0;
let inc=closure mut [copy n:int] ():int { n=n+1; return n; };
print(inc()); print(inc()); print(invoke(inc));
print(n);
""", "1\n2\n3\n0\n")
        expect(tmp, "inferred copy of fn", """
let base:int=10;
let f=closure [copy base:int] (x:int):int { return x+base; };
let g=f;
print(f(1)); print(g(2));
""", "11\n12\n")
        expect(tmp, "inferred const binding fn", """
let base:int=10;
const f=closure [copy base:int] (x:int):int { return x+base; };
print(f(32));
""", "42\n")
        expect_reject(tmp, "mut call on const", """
let n:int=0;
const inc=closure mut [copy n:int] ():int { n=n+1; return n; };
print(inc());
""", "mutable")
        expect_reject(tmp, "assign capture in fn", """
let n:int=0;
let f=closure [copy n:int] ():int { n=n+1; return n; };
print(f());
""", "Fn closure")
        expect(tmp, "inferred once", TICKET + """
let t=Ticket(7);
let job=closure once [move t:Ticket] ():int { return t.id; };
print(job());
""", "drop ticket 7\n7\n")
        expect_reject(tmp, "inferred once twice", """
let job=closure once ():int { return 1; };
print(job()); print(job());
""", "FnOnce")
        expect_reject(tmp, "use after move capture", TICKET + """
let t=Ticket(7);
let job=closure once [move t:Ticket] ():int { return t.id; };
print(t.id);
""", "move")
        expect_reject(tmp, "copy resource capture", TICKET + """
let t=Ticket(7);
let f=closure [copy t:Ticket] ():int { return t.id; };
print(f());
""", "copy capture of a move-only")
        expect(tmp, "move scalar capture consumes", """
let base:int=40;
let f=closure [move base:int] (x:int):int { return x+base; };
print(f(2));
""", "42\n")
        expect_reject(tmp, "move scalar use after", """
let base:int=40;
let f=closure [move base:int] (x:int):int { return x+base; };
print(base);
""", "move")

        # ---- capture diagnostics ----
        expect_reject(tmp, "undeclared capture", """
let base:int=40;
let f=closure (x:int):int { return x+base; };
print(f(2));
""", "capture")
        expect_reject(tmp, "duplicate capture", """
let base:int=40;
let f=closure [copy base:int, copy base:int] (x:int):int { return x+base; };
print(f(2));
""", "duplicate closure capture")
        expect_reject(tmp, "param shadows capture", """
let base:int=40;
let f=closure [copy base:int] (base:int):int { return base; };
print(f(2));
""", "shadows a capture")
        expect_reject(tmp, "local shadows capture", """
let base:int=40;
let f=closure [copy base:int] (x:int):int { let base:int=1; return x+base; };
print(f(2));
""", "shadows a closure capture")
        expect_reject(tmp, "capture type mismatch", """
let base:int=40;
let f=closure [copy base:long long] (x:int):int { return x; };
print(f(2));
""", "capture type mismatch")
        expect_reject(tmp, "capture mode missing", """
let base:int=40;
let f=closure [base:int] (x:int):int { return x+base; };
print(f(2));
""", "capture requires")
        expect_reject(tmp, "capture unknown binding", """
let f=closure [copy missing:int] (x:int):int { return x+missing; };
print(f(2));
""", "live binding")

        # ---- borrow / borrow_mut ----
        expect(tmp, "borrow observes mutation", """
let x:int=1;
let f=closure [borrow x:int] (y:int):int { return x+y; };
print(f(10));
x=41;
print(f(1));
""", "11\n42\n")
        expect(tmp, "borrow_mut assigns", """
let x:int=1;
let f=closure mut [borrow_mut x:int] ():int { x=x+41; return x; };
print(f());
drop(f);
print(x);
""", "42\n42\n")
        expect_reject(tmp, "borrow_mut alias access", """
let x:int=1;
let f=closure mut [borrow_mut x:int] ():int { x=x+1; return x; };
print(x);
""", "exclusively borrowed")
        expect_reject(tmp, "borrow assign in body", """
let x:int=1;
let f=closure [borrow x:int] ():int { x=2; return x; };
print(f());
""", "borrow capture")
        expect(tmp, "borrow resource read", TICKET + """
let t=Ticket(9);
let f=closure [borrow t:Ticket] ():int { return t.id; };
print(f());
drop(f);
print(t.id);
""", "9\n9\ndrop ticket 9\n")
        expect_reject(tmp, "borrowed resource move", TICKET + """
let t=Ticket(9);
let f=closure [borrow t:Ticket] ():int { return t.id; };
let u=move t;
print(u.id);
""", "borrow")
        expect_reject(tmp, "borrowed resource drop", TICKET + """
let t=Ticket(9);
let f=closure [borrow t:Ticket] ():int { return t.id; };
drop(t);
""", "borrow")
        expect_reject(tmp, "borrow_mut conflict", """
let x:int=1;
let f=closure [borrow x:int] ():int { return x; };
let g=closure mut [borrow_mut x:int] ():int { x=2; return x; };
print(f());
""", "conflicts with a live borrow")
        expect(tmp, "two shared borrows", """
let x:int=20;
let f=closure [borrow x:int] ():int { return x; };
let g=closure [borrow x:int] ():int { return x+22; };
print(f()+g()-20);
""", "42\n")

        # ---- named erased types ----
        expect(tmp, "named fn", """
closure Adder(x:int):int;
let base:int=40;
let f:Adder=closure [copy base:int] (x:int):int { return x+base; };
print(f(2)); print(invoke(f,1)); print(f.call(0));
""", "42\n41\n40\n")
        expect(tmp, "named mut counter", """
closure mut Counter():int;
let n:int=0;
let inc:Counter=closure mut [copy n:int] ():int { n=n+1; return n; };
print(inc()); print(inc());
""", "1\n2\n")
        expect(tmp, "named once job", TICKET + """
closure once Job():void;
let t=Ticket(7);
let job:Job=closure once [move t:Ticket] ():void { print(t.id); };
job();
print("after");
""", "7\ndrop ticket 7\nafter\n")
        expect_reject(tmp, "named once twice", """
closure once Job():int;
let job:Job=closure once ():int { return 1; };
print(job()); print(job());
""", "FnOnce")
        expect(tmp, "named cleanup on scope exit", TICKET + """
closure once Job():void;
if true {
    let t=Ticket(3);
    let job:Job=closure once [move t:Ticket] ():void { print(t.id); };
    print("inside");
}
print("outside");
""", "inside\ndrop ticket 3\noutside\n")
        expect(tmp, "named assignment replaces and cleans", TICKET + """
closure Adder(x:int):int;
let a=Ticket(1);
let f:Adder=closure [move a:Ticket] (x:int):int { return x+a.id; };
print(f(10));
let b=Ticket(2);
f=closure [move b:Ticket] (x:int):int { return x+b.id; };
print(f(20));
""", "11\ndrop ticket 1\n22\ndrop ticket 2\n")
        expect(tmp, "named pass and return", """
closure Adder(x:int):int;
function apply(f:Adder,x:int):int { return f(x); }
function make(base:int):Adder {
    return closure [copy base:int] (x:int):int { return x+base; };
}
let f=make(40);
print(apply(f,2));
let g=make(1);
print(g(41));
""", "42\n42\n")
        expect(tmp, "named conversion from variable", """
closure Adder(x:int):int;
let base:int=40;
let g=closure [copy base:int] (x:int):int { return x+base; };
let f:Adder=g;
print(f(2)); print(g(1));
""", "42\n41\n")
        expect(tmp, "mode widening fn to mut and once", """
closure Adder(x:int):int;
closure mut MAdder(x:int):int;
closure once OAdder(x:int):int;
let base:int=40;
let f:MAdder=closure [copy base:int] (x:int):int { return x+base; };
print(f(2));
let g:OAdder=closure mut [copy base:int] (x:int):int { return x+base; };
print(g(1));
""", "42\n41\n")
        expect_reject(tmp, "mode narrowing mut to fn", """
closure Adder(x:int):int;
let n:int=0;
let f:Adder=closure mut [copy n:int] (x:int):int { n=n+1; return x+n; };
print(f(1));
""", "mode mismatch")
        expect_reject(tmp, "signature mismatch", """
closure Adder(x:int):int;
let f:Adder=closure (x:long long):long long { return x; };
print(f(1));
""", "mismatch")
        expect(tmp, "heterogeneous vector", """
import "std/vector.nx";
closure Adder(x:int):int;
let v=Vector<Adder>();
let a:int=10; let b:int=20;
v.push(closure [copy a:int] (x:int):int { return x+a; });
v.push(closure [copy b:int] (x:int):int { return x+b; });
let f=v.pop();
print(f(22));
let g=v.pop();
print(g(32));
""", "42\n42\n")
        expect(tmp, "struct field", """
closure Adder(x:int):int;
struct Holder { f:Adder; }
let base:int=40;
let h=Holder(closure [copy base:int] (x:int):int { return x+base; });
print(h.f(2));
print(invoke(h.f,1));
""", "42\n41\n")
        expect(tmp, "class field assign", TICKET + """
closure Adder(x:int):int;
class Holder { public let f:Adder;
    public constructor(g:Adder){self.f=move g;} }
let a=Ticket(1);
let h=Holder(closure [move a:Ticket] (x:int):int { return x+a.id; });
print(h.f(10));
let b=Ticket(2);
h.f=closure [move b:Ticket] (x:int):int { return x+b.id; };
print(h.f(20));
""", "11\ndrop ticket 1\n22\ndrop ticket 2\n")
        expect(tmp, "named to named widening", """
closure Adder(x:int):int;
closure once OAdder(x:int):int;
let base:int=40;
let f:Adder=closure [copy base:int] (x:int):int { return x+base; };
let g:OAdder=f;
print(g(2));
""", "42\n")

        # ---- borrow escape ----
        expect_reject(tmp, "borrow escape named", """
closure Adder(x:int):int;
let x:int=1;
let f:Adder=closure [borrow x:int] (y:int):int { return x+y; };
print(f(1));
""", "cannot escape")
        expect_reject(tmp, "borrow escape return", """
function make():int {
    let x:int=1;
    let f=closure [borrow x:int] ():int { return x; };
    return f;
}
print(make());
""", "borrow")
        expect_reject(tmp, "borrow escape vector", """
import "std/vector.nx";
let x:int=1;
let f=closure [borrow x:int] ():int { return x; };
let v=Vector<int>();
print(f());
""", "borrow") if False else None
        expect_reject(tmp, "borrow escape field", """
struct Holder { f:int; }
let x:int=1;
let f=closure [borrow x:int] ():int { return x; };
let h=Holder(f);
print(h.f);
""", "borrow")

        # ---- nested, generic, recursion ----
        expect(tmp, "nested copy capture", """
let base:int=40;
let outer=closure [copy base:int] (x:int):int {
    let inner=closure [copy base:int] (y:int):int { return y+base; };
    return inner(x);
};
print(outer(2));
""", "42\n")
        expect(tmp, "nested named return", """
closure Adder(x:int):int;
let base:int=40;
let outer=closure [copy base:int] ():Adder {
    return closure [copy base:int] (y:int):int { return y+base; };
};
let f=outer();
print(f(2));
""", "42\n")
        expect(tmp, "generic apply inferred and named", """
closure Adder(x:int):int;
function apply<T>(f:T,x:int):int { return f(x); }
let base:int=40;
let g=closure [copy base:int] (x:int):int { return x+base; };
print(apply(g,2));
let f:Adder=closure [copy base:int] (x:int):int { return x+base; };
print(apply(f,1));
""", "42\n41\n")
        expect(tmp, "generic capture T", """
function make<T>(value:T):T {
    let f=closure [copy value:T] ():T { return value; };
    return f();
}
print(make<int>(42));
print(make<long long>(7));
""", "42\n7\n")
        expect(tmp, "generic named return capture T", """
closure Adder(x:int):int;
function make<T>(value:T):Adder {
    return closure [copy value:T] (x:int):int { return x+(int)value; };
}
let f=make<int>(40);
print(f(2));
let g=make<long long>(41);
print(g(1));
""", "42\n42\n")
        expect(tmp, "recursion rec capture", """
closure Fact(x:int):int;
let fact:Fact=closure [rec fact:Fact] (x:int):int {
    if x<=1 { return 1; }
    return x*fact(x-1);
};
print(fact(5));
""", "120\n")
        expect_reject(tmp, "rec without named assignment", """
closure Fact(x:int):int;
let fact=closure [rec fact:Fact] (x:int):int { return x; };
print(fact(1));
""", "recursive closure")

        # ---- misc semantics ----
        expect(tmp, "closure in condition and loop", """
let total:int=0;
for i in range(0,3) {
    let f=closure [copy i:long long] ():long long { return i; };
    total=total+(int)f();
}
print(total);
""", "3\n")
        expect(tmp, "void closure discard", """
let x:int=0;
let f=closure [copy x:int] ():void { print(x+42); };
f();
invoke(f);
""", "42\n42\n")
        expect_reject(tmp, "void closure as value", """
let f=closure ():void { print(1); };
print(f());
""", "void")
        expect_reject(tmp, "global closure", """
closure Adder(x:int):int;
static let f:Adder=closure (x:int):int { return x; };
print(f(1));
""", "global")
        expect_reject(tmp, "seed rejects closures", """
let f=closure (x:int):int { return x; };
print(f(1));
""", "closure", compiler=SEED)
        expect(tmp, "example shapes O0", """
closure Adder(x:int):int;
closure mut Counter():int;
let base:int=40;
let f:Adder=closure [copy base:int] (x:int):int { return x+base; };
let n:int=0;
let inc:Counter=closure mut [copy n:int] ():int { n=n+1; return n; };
print(f(2)); print(inc()); print(inc());
""", "42\n1\n2\n", opt="-O0")


        # ---- deeper semantics ----
        expect(tmp, "borrow generic apply allowed", """
function apply<T>(f:T,x:int):int { return f(x); }
let x:int=40;
let f=closure [borrow x:int] (y:int):int { return x+y; };
print(apply(f,2));
x=41;
print(f(1));
""", "42\n42\n")
        expect_reject(tmp, "borrow escape named param", """
closure Adder(x:int):int;
function apply(f:Adder,x:int):int { return f(x); }
let x:int=40;
let f=closure [borrow x:int] (y:int):int { return x+y; };
print(apply(f,2));
""", "cannot escape")
        expect_reject(tmp, "borrow escape vector push", """
import "std/vector.nx";
closure Adder(x:int):int;
let x:int=40;
let v=Vector<Adder>();
v.push(closure [borrow x:int] (y:int):int { return x+y; });
print(x);
""", "cannot escape")
        expect_reject(tmp, "borrow escape field assign", """
closure Adder(x:int):int;
struct Holder { f:Adder; }
let base:int=1;
let h=Holder(closure [copy base:int] (y:int):int { return y+base; });
let x:int=40;
h.f=closure [borrow x:int] (y:int):int { return x+y; };
print(h.f(2));
""", "cannot escape")
        expect(tmp, "nested borrow_mut outer capture", """
let n:int=0;
let outer=closure mut [copy n:int] ():int {
    let inner=closure mut [borrow_mut n:int] ():int { n=n+42; return n; };
    let result=inner();
    drop(inner);
    return result+n;
};
print(outer());
""", "84\n")
        expect(tmp, "named bool and record params", """
struct Point { x:int; y:int; }
closure Score(p:Point,flag:bool):int;
let base:int=1;
let f:Score=closure [copy base:int] (p:Point,flag:bool):int {
    if flag { return p.x+p.y+base; }
    return base;
};
print(f(Point(20,21),true));
print(f(Point(20,21),false));
""", "42\n1\n")
        expect(tmp, "capture string and bool", """
let name="Nox";
let flag=true;
let f=closure [copy name:string, copy flag:bool] ():void {
    if flag { print(name); }
};
f();
""", "Nox\n")
        expect(tmp, "mut field counter", """
closure mut Counter():int;
struct Holder { f:Counter; }
let n:int=0;
let h=Holder(closure mut [copy n:int] ():int { n=n+1; return n; });
print(h.f()); print(h.f());
""", "1\n2\n")
        expect_reject(tmp, "once field call", """
closure once Job():int;
struct Holder { f:Job; }
let h=Holder(closure once ():int { return 42; });
print(h.f());
""", "FnOnce call requires a named binding")
        expect(tmp, "recursion cleanup once", TICKET + """
closure Fact(x:int):int;
let t=Ticket(1);
let fact:Fact=closure [rec fact:Fact, move t:Ticket] (x:int):int {
    if x<=1 { return t.id; }
    return x*fact(x-1);
};
print(fact(4));
""", "24\ndrop ticket 1\n")
        expect(tmp, "method capture self borrow", """
class Counter { public let value:int;
    public constructor(v:int){self.value=v;}
    public const function make():int {
        let f=closure [borrow self:Counter] (x:int):int { return self.value+x; };
        return f(2);
    } }
let c=Counter(40);
print(c.make());
""", "42\n")
        expect(tmp, "capture parameter", """
function add(base:int):int {
    let f=closure [copy base:int] (x:int):int { return x+base; };
    return f(2);
}
print(add(40));
""", "42\n")
        expect_reject(tmp, "defer closure", """
let f=closure ():void { print(1); };
defer f();
""", "defer of a closure")
        expect(tmp, "invoke literal once", """
print(invoke(closure once (x:int):int { return x+42; },0));
""", "42\n")
        expect(tmp, "match arm conversion", """
closure Adder(x:int):int;
let base:int=40;
let f:Adder=match(true,true:closure [copy base:int] (x:int):int { return x+base; },false:closure (x:int):int { return x; });
print(f(2));
""", "42\n")
        expect(tmp, "heterogeneous cleanup order", """
import "std/vector.nx";
""" + TICKET + """
closure once Job():void;
let v=Vector<Job>();
let a=Ticket(1); let b=Ticket(2);
v.push(closure once [move a:Ticket] ():void { print(a.id); });
v.push(closure once [move b:Ticket] ():void { print(b.id); });
print("stored");
""", "stored\ndrop ticket 2\ndrop ticket 1\n")
        # audit-heap: erased env freed exactly once
        r, exe = build(tmp, TICKET + """
closure Adder(x:int):int;
let t=Ticket(5);
let f:Adder=closure [move t:Ticket] (x:int):int { return x+t.id; };
print(f(37));
""", extra=("--audit-heap",))
        if r.returncode != 0:
            check("audit heap erased", False, (r.stdout+r.stderr)[:300])
        else:
            q = subprocess.run([str(exe)], capture_output=True, text=True, timeout=30)
            check("audit heap erased", q.stdout == "42\ndrop ticket 5\n" and
                  "0 live blocks, 0 live bytes" in q.stderr,
                  f"out={q.stdout!r} err={q.stderr!r}")

    for failure in failures:
        print("FAIL", failure)
    print(f"closures: {checks - len(failures)}/{checks} PASS")
    if failures:
        raise SystemExit(1)

if __name__ == "__main__":
    main()
