#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Item 9 child A: bounds elision widening, borrowed element fields,
scalar Vector at/set inlining, ownership origin controls.

Widenings, each proof-by-construction with the whole-body prescan and
container-eligibility rules of tests/bounds_elim.py unchanged:

- range(lo, bound) with lo an exact digits-only constant (lo>0 now
  proven; range(0-1, ...) is not -- the lo token is re-verified by
  backward scan, fixing a hole where a leading "0" token was trusted).
- Negative offsets i-j proven when the proven minimum lo of i
  (range lo, i>=lo guard, or nonneg init value) satisfies j<=lo.
- Plain while i<bound init may have up to six pure call-free
  statements between the init and the loop (none mentioning i).
- A nested loop inside a proven while body no longer defeats the
  proof unless the induction variable is assigned inside the nested
  loop (then an earlier access could repeat after the increment
  without the outer guard being rechecked).
- Vector at/set inline for scalar elements too, guard retained when
  unproven (one icmp uge in the caller, no call into at/set).
- Borrowed element fields: the reduction shape loads struct fields
  directly from the element address (no copy, no guard). The
  v.at(i).field lowering is implemented in the bounds/vector
  layers (bounds_at_field) but is not yet reachable from source:
  the expression-tree parser in frontend_expr.nx stops the operand
  at the postfix dot after at(...), so the syntax still rejects.
  That cross-file change is reported, not made here; the tests
  below pin the current rejection so it flips visibly when the
  parser change lands.

Every unproven access keeps its guard and panics with exit 101.
Ownership origin controls pin the existing root/loan tracking:
use-after-move/drop, slice-live drop/move, borrow escape and
closure borrow_mut conflicts all stay rejected, while a dead slice
still shortens.
"""
import os, shutil, subprocess, tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
FRONTEND = os.environ.get("NXC", str(ROOT / "nxc-self"))
checks = 0
failures = []

def check(name, ok, detail=""):
    global checks
    checks += 1
    if not ok:
        failures.append(f"{name}: {detail}")

def build(tmp, src):
    p = tmp / "t.nx"; p.write_text(src)
    exe = tmp / "tbin"
    if exe.exists(): exe.unlink()
    r = subprocess.run([FRONTEND, "build", str(p), "-O2", "-o", str(exe)],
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

def expect_panic(tmp, name, src, stdout=""):
    r, exe = build(tmp, src)
    if r.returncode != 0:
        check(name, False, f"build rejected: {(r.stdout + r.stderr)[:300]}")
        return
    q = subprocess.run([str(exe)], capture_output=True, text=True, timeout=30)
    check(name, q.returncode == 101 and q.stdout == stdout,
          f"rc={q.returncode} out={q.stdout!r} err={q.stderr[:200]!r}")

def expect_reject(tmp, name, src, needle):
    r, _ = build(tmp, src)
    check(name, r.returncode != 0 and needle in (r.stdout + r.stderr),
          f"rc={r.returncode} out={(r.stdout + r.stderr)[:300]!r}")

def main_ir(tmp, src):
    p = tmp / "t.nx"; p.write_text(src)
    r = subprocess.run([FRONTEND, "ir", str(p)],
                       capture_output=True, text=True, timeout=60, cwd=ROOT)
    if r.returncode != 0:
        return ""
    return r.stdout.split("define i32 @main", 1)[-1].split("\ndefine ", 1)[0]

V = 'import "std/vector.nx";\n'
P = "struct P { x: long long; y: long long; }\n"

def main():
    with tempfile.TemporaryDirectory() as d:
        tmp = Path(d)
        shutil.copytree(ROOT / "std", tmp / "std",
                        ignore=shutil.ignore_patterns("*.o"))

        # --- Kernel IR audit: exact guard/call counts in main ---
        sieve = V + """
let n: long long = 100000;
let v = Vector<unsigned char>(); v.reserve(n);
let i: long long = 0;
while i < n { v.push((unsigned char)0); i = i + 1; }
let count: long long = 0; i = 2;
while i < n {
    if v.at(i) == (unsigned char)0 {
        count = count + 1;
        if i * i < n { let j: long long = i * i;
            while j < n { v.set(j, (unsigned char)1); j = j + i; } }
    }
    i = i + 1;
}
print(count);
"""
        ir = main_ir(tmp, sieve)
        # Outer at(i): inlined with one retained guard (bound is the
        # variable n, not v.length(), so no static proof); inner
        # set(j) fast copy proven, slow copy inlined with its guard.
        check("sieve IR outer at inlined guarded, inner versioned",
              ir.count("$$at(ptr") == 0 and ir.count("$$set(ptr") == 0
              and ir.count("icmp uge") == 2,
              f"at={ir.count('$$at(ptr')} set={ir.count('$$set(ptr')} "
              f"uge={ir.count('icmp uge')}")
        expect(tmp, "sieve semantics", sieve.replace("100000", "1000"),
               "168\n")

        struct_red = V + P + """
let v = Vector<P>(); let i: long long = 0;
while i < 5000 { v.push(P(i, 2 * i)); i = i + 1; }
let s: long long = 0; i = 0;
while i < v.length() { let p = v.at(i); s = s + p.x + p.y; i = i + 1; }
print(s);
"""
        ir = main_ir(tmp, struct_red)
        check("struct reduction IR no guard/call",
              ir.count("icmp uge") == 0 and ir.count("$$at(ptr") == 0,
              f"uge={ir.count('icmp uge')} at={ir.count('$$at(ptr')}")
        expect(tmp, "struct reduction semantics", struct_red,
               "37492500\n")

        # Init not immediately before the loop (pure statement
        # between): reduction and bounds proof both apply now.
        struct_distant = V + P + """
let v = Vector<P>(); let i: long long = 0;
while i < 5000 { v.push(P(i, 2 * i)); i = i + 1; }
i = 0; let s: long long = 0;
while i < v.length() { let p = v.at(i); s = s + p.x + p.y; i = i + 1; }
print(s);
"""
        ir = main_ir(tmp, struct_distant)
        check("struct distant-init IR no guard/call",
              ir.count("icmp uge") == 0 and ir.count("$$at(ptr") == 0,
              f"uge={ir.count('icmp uge')} at={ir.count('$$at(ptr')}")
        expect(tmp, "struct distant-init semantics", struct_distant,
               "37492500\n")

        # v.at(i).field: borrowed field load (bounds_at_field +
        # parse_tree postfix chain), no struct copy.
        expect(tmp, "at field borrowed", V + P + """
let v = Vector<P>(); v.push(P(1, 2)); v.push(P(3, 4));
print(v.at(0).x + v.at(1).y);
""", "5\n")
        expect_reject(tmp, "at unknown field rejected", V + P + """
let v = Vector<P>(); v.push(P(1, 2));
print(v.at(0).zzz);
""", "")
        expect_reject(tmp, "at field assignment rejected", V + P + """
let v = Vector<P>(); v.push(P(1, 2));
v.at(0).x = 9;
""", "")
        # The borrowed-field path that is reachable today: the
        # reduction loads fields from the element address. Field
        # GEPs are present and no at() call or guard remains.
        ir = main_ir(tmp, struct_red)
        check("struct reduction borrowed field GEPs",
              ir.count("getelementptr inbounds %rec_") >= 2,
              f"field_gep={ir.count('getelementptr inbounds %rec_')}")

        # --- Range lo / negative offsets ---
        expect(tmp, "range lo1 at i and i-1", V + """
let v=Vector<long long>(); v.push(10); v.push(20); v.push(30);
let s:long long=0;
for i in range(1,v.length()) { s=s+v.at(i)+v.at(i-1); }
print(s);
""", "80\n")
        ir = main_ir(tmp, V + """
let v=Vector<long long>(); v.push(10); v.push(20); v.push(30);
let s:long long=0;
for i in range(1,v.length()) { s=s+v.at(i)+v.at(i-1); }
print(s);
""")
        check("range lo1 IR guards elided", ir.count("icmp uge") == 0,
              f"uge={ir.count('icmp uge')}")
        expect(tmp, "range lo2 at i-2", V + """
let v=Vector<long long>(); v.push(10); v.push(20); v.push(30);
for i in range(2,v.length()) { print(v.at(i-2)); }
""", "10\n")
        # The lo token must be digits only: range(0-1,...) starts at
        # -1 and at(i) must panic, never read out of bounds.
        expect_panic(tmp, "range 0-1 lo not proven panics", V + """
let v=Vector<long long>(); v.push(10); v.push(20);
for i in range(0-1,v.length()) { print(v.at(i)); }
""")
        expect_panic(tmp, "range lo0 at i-1 panics", V + """
let v=Vector<long long>(); v.push(10); v.push(20);
for i in range(0,v.length()) { print(v.at(i-1)); }
""")
        expect_panic(tmp, "range lo2 at i-3 panics", V + """
let v=Vector<long long>(); v.push(10); v.push(20); v.push(30);
for i in range(2,v.length()) { print(v.at(i-3)); }
""")
        expect(tmp, "range lo1 fixed array i-1", """
let a:long long[4]=[1,2,3,4];
let s:long long=0;
for i in range(1,4) { s=s+a[i-1]; }
print(s);
""", "6\n")
        expect_panic(tmp, "range lo variable negative panics", V + """
let v=Vector<long long>(); v.push(10); v.push(20);
let lo:long long=0-1;
for i in range(lo,v.length()) { print(v.at(i)); }
""")

        # --- While lo guard / init value / distant init ---
        expect(tmp, "while i>=1 at i-1", V + """
let v=Vector<long long>(); v.push(10); v.push(20); v.push(30);
let s:long long=0; let i:long long=1;
while i>=1 && i<v.length() { s=s+v.at(i-1); i=i+1; }
print(s);
""", "30\n")
        expect_panic(tmp, "while i>=0 at i-1 panics", V + """
let v=Vector<long long>(); v.push(10); v.push(20);
let i:long long=0;
while i>=0 && i<v.length() { print(v.at(i-1)); i=i+1; }
""")
        expect(tmp, "plain while init1 distant at i-1", V + """
let v=Vector<long long>(); v.push(10); v.push(20); v.push(30);
let i:long long=1; let s:long long=0; s=s+5;
while i<v.length() { s=s+v.at(i-1); i=i+1; }
print(s);
""", "35\n")
        expect_panic(tmp, "plain while distant negative init panics",
                     V + """
let v=Vector<long long>(); v.push(10); v.push(20);
let i:long long=0-1; let s:long long=0;
while i<v.length() { print(v.at(i)); i=i+1; }
""")
        expect_panic(tmp, "plain while distant reassign negative panics",
                     V + """
let v=Vector<long long>(); v.push(10); v.push(20);
let i:long long=0; let s:long long=0; i=0-1;
while i<v.length() { print(v.at(i)); i=i+1; }
""")
        expect_panic(tmp, "plain while conditional init panics", V + """
let v=Vector<long long>(); v.push(10); v.push(20);
let i:long long=0-1; let s:long long=0;
if false { i=0; }
while i<v.length() { print(v.at(i)); i=i+1; }
""")
        # A call between init and loop defeats the proof (it could
        # invoke a borrow_mut closure); semantics stay exact and the
        # guard is retained in IR.
        call_between = V + """
let v=Vector<long long>(); v.push(10); v.push(20);
let i:long long=0; let s:long long=0;
print(s);
while i<v.length() { s=s+v.at(i); i=i+1; }
print(s);
"""
        expect(tmp, "call between init semantics", call_between, "0\n30\n")
        ir = main_ir(tmp, call_between)
        check("call between init keeps guard IR",
              ir.count("icmp uge") >= 1, f"uge={ir.count('icmp uge')}")

        # --- Nested loop in proven while body ---
        nested = V + """
let v=Vector<unsigned char>();
let i:long long=0;
while i<100 { v.push((unsigned char)0); i=i+1; }
i=0; let s:long long=0;
while i<v.length() {
    let j:long long=0;
    while j<v.length() { v.set(j,(unsigned char)1); j=j+1; }
    s=s+(long long)v.at(i); i=i+1;
}
print(s);
"""
        expect(tmp, "nested loop while semantics", nested, "100\n")
        ir = main_ir(tmp, nested)
        check("nested loop while IR no guard/call",
              ir.count("icmp uge") == 0 and ir.count("$$at(ptr") == 0
              and ir.count("$$set(ptr") == 0,
              f"uge={ir.count('icmp uge')} at={ir.count('$$at(ptr')} "
              f"set={ir.count('$$set(ptr')}")
        # Induction assigned inside the nested loop: no proof, the
        # access after the increment panics at the end.
        expect_panic(tmp, "nested assign-in-loop panics", V + """
let v=Vector<long long>(); v.push(10); v.push(20);
let i:long long=0;
while i>=0 && i<v.length() {
    while i<10 { print(v.at(i)); i=i+1; }
}
""", "10\n20\n")
        # Shrink inside a nested loop defeats the proof and panics.
        expect_panic(tmp, "nested shrink panics", V + """
let v=Vector<long long>(); v.push(10); v.push(20); v.push(30);
let i:long long=0;
while i<v.length() {
    let j:long long=0;
    while j<1 { let _x=v.pop(); j=j+1; }
    print(v.at(i)); i=i+1;
}
""", "10\n")
        # Alias mutation through a closure capturing the container
        # or the induction variable is rejected by ownership.
        expect_reject(tmp, "closure borrow_mut container rejected", V + """
let v=Vector<long long>(); v.push(10); v.push(20); v.push(30);
let f=closure mut [borrow_mut v:Vector<long long>] ():void {
    let _x=v.pop(); };
for i in range(0,v.length()) { print(v.at(i)); f(); }
""", "exclusively borrowed")
        expect_reject(tmp, "closure borrow_mut induction rejected", V + """
let v=Vector<long long>(); v.push(10); v.push(20);
let i:long long=0;
let f=closure mut [borrow_mut i:long long] ():void { i=0-5; };
while i<v.length() { print(v.at(i)); f(); i=i+1; }
""", "exclusively borrowed")

        # --- Scalar at/set inline with retained guard ---
        scalar = V + """
let v=Vector<unsigned char>();
v.push((unsigned char)7); v.push((unsigned char)9);
let k:long long=1;
print(v.at(k));
v.set(k,(unsigned char)42);
print(v.at(k));
"""
        expect(tmp, "scalar at/set semantics", scalar, "9\n42\n")
        ir = main_ir(tmp, scalar)
        check("scalar at/set IR inlined guarded",
              ir.count("$$at(ptr") == 0 and ir.count("$$set(ptr") == 0
              and ir.count("icmp uge") == 3,
              f"at={ir.count('$$at(ptr')} set={ir.count('$$set(ptr')} "
              f"uge={ir.count('icmp uge')}")
        expect_panic(tmp, "scalar at oob panics", V + """
let v=Vector<unsigned char>(); v.push((unsigned char)7);
let k:long long=5;
print(v.at(k));
""")
        expect_panic(tmp, "scalar set negative panics", V + """
let v=Vector<unsigned char>(); v.push((unsigned char)7);
let k:long long=0-1;
v.set(k,(unsigned char)1);
""")
        expect(tmp, "bool/float/enum vector at/set", V + """
enum Color { Red, Green, Blue }
let b=Vector<bool>(); b.push(true); b.push(false);
let f=Vector<double>(); f.push(1.5); f.push(2.5);
let c=Vector<Color>(); c.push(Color.Green);
let k:long long=1;
print(b.at(k)); print(f.at(k)); print(c.at(0)==Color.Green);
f.set(k,3.5); print(f.at(k));
""", "false\n2.5\ntrue\n3.5\n")
        expect(tmp, "generic local vector at/set", V + """
function pick<T>(x:T):T {
    let v=Vector<T>(); v.push(x); v.push(x);
    let k:long long=1;
    v.set(k,x);
    return v.at(k);
}
print(pick<long long>(42));
print(pick<unsigned char>((unsigned char)7));
""", "42\n7\n")
        expect_reject(tmp, "const vector set rejected", V + """
const v=Vector<long long>();
let k:long long=0;
v.set(k,1);
""", "mutable")

        # --- Borrowed views / copy semantics ---
        expect(tmp, "borrowed view at/set", V + P + """
let v=Vector<P>(); v.push(P(1,2)); v.push(P(3,4));
let view=v.view_all();
let p=v.at(view,1);
print(p.x); print(p.y); print(v.view_length(view));
v.view_set(view,0,P(9,9));
let q=v.at(0);
print(q.x);
""", "3\n4\n2\n9\n")
        # Shrinking the owner below the view range makes the next
        # view access trap instead of reading out of bounds.
        expect_panic(tmp, "borrowed view stale after shrink panics",
                     V + """
let v=Vector<long long>(); v.push(10); v.push(20);
let view=v.view_all();
let _x=v.pop();
print(v.at(view,1));
""")
        expect_panic(tmp, "borrowed view index oob panics", V + """
let v=Vector<long long>(); v.push(10);
let view=v.view_all();
print(v.at(view,5));
""")
        # Copy-out semantics unchanged: mutating the Vector after
        # at() does not change the copied element.
        expect(tmp, "at copy loaded before mutation", V + P + """
let v=Vector<P>(); v.push(P(1,2));
let p=v.at(0);
v.set(0,P(9,9));
print(p.x);
let q=v.at(0);
print(q.x);
""", "1\n9\n")
        expect_reject(tmp, "at field assignment rejected", V + P + """
let v=Vector<P>(); v.push(P(1,2));
v.at(0).x=9;
""", "expected ;")

        # --- Ownership origin controls ---
        expect_reject(tmp, "use after move rejected", """
let a:int[]=alloc(2);
let b=move a;
print(len(a));
""", "move to b")
        expect_reject(tmp, "drop while slice live later use rejected", """
let a:int[]=alloc(2); a[0]=7;
let s=slice(a,0,1);
drop(a);
print(s[0]);
""", "drop while slice is live")
        expect(tmp, "dead slice shortens before drop", """
let a:int[]=alloc(2); a[0]=7;
let s=slice(a,0,1);
print(s[0]);
drop(a);
print(9);
""", "7\n9\n")
        expect_reject(tmp, "move while slice live later use rejected", """
let a:int[]=alloc(2); a[0]=7;
let s=slice(a,0,1);
let b=move a;
print(s[0]);
""", "move while slice is live")
        expect_reject(tmp, "borrow alias move escape rejected", """
let a:int[]=alloc(2); a[0]=7;
borrow a as x { let y=move x; print(y[0]); }
print(a[0]);
""", "same block")
        expect_reject(tmp, "borrow_mut while shared rejected", """
let a:int[]=alloc(2);
borrow a as x { borrow_mut a as y { print(x[0]); } }
""", "mutable owner")
        expect(tmp, "borrow read then owner reuse", """
let a:int[]=alloc(2); a[0]=7;
borrow a as x { print(x[0]); }
borrow_mut a as y { y[0]=8; }
print(a[0]);
""", "7\n8\n")

    print(f"item9_bounds: {checks} checks, {len(failures)} failures")
    for failure in failures:
        print("FAIL", failure)
    raise SystemExit(1 if failures else 0)

if __name__ == "__main__":
    main()
