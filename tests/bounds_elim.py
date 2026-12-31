#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Bounds-check elimination and edge snapshots (0.122).

A range(0, len(v)-k) / range(0, v.length()-k) /
range(0, storage_count()-k) / range(0, N) loop, and a
while loop whose whole condition is exactly
i>=0 && i<len(v) (either order; v.length(),
storage_count() and constant bounds likewise), and a
plain while i<len(v) whose immediately preceding
statement assigns i a nonneg constant, prove
accesses at i+j for j<=k (v[i+j], s[i+j], v.at(i+j),
v.set(i+j,x), storage_get/set(i+j), fixed-array a[i+j]
when bound+j fits, constant a[k]) when a whole-body
token prescan shows nothing can shrink the container or
move the induction variable on any iteration. The bound
must end the range/condition exactly: range(0, len(v)+1)
is not proven. A while variable may only be assigned
i=i+<positive const> as a statement with no nested loop
in the body, and accesses after the first assignment are
not proven. The redundant guard (and, for Vector.at/set,
the call) is omitted; every unproven access keeps its
guard and panics with exit 101. Global/aliased
containers and bodies that shrink, assign the induction
variable otherwise, or create closures are not proven.

Edge snapshots: if/loop/switch/break ownership joins use
capture windows over the segmented binding table instead
of materialized table strings; the join diagnostics and
cleanup behavior pinned below are unchanged.
"""
import shutil, subprocess, tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
FRONTEND = str(ROOT / "nxc-self")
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

def ir_of(tmp, src):
    p = tmp / "t.nx"; p.write_text(src)
    r = subprocess.run([FRONTEND, "ir", str(p)],
                       capture_output=True, text=True, timeout=60, cwd=ROOT)
    return r

VECTOR = 'import "std/vector.nx";\n'

def main():
    with tempfile.TemporaryDirectory() as d:
        tmp = Path(d)
        shutil.copytree(ROOT / "std", tmp / "std",
                        ignore=shutil.ignore_patterns("*.o"))

        # Proven accesses run and keep exact semantics.
        expect(tmp, "vector at/set range length", VECTOR + """
let v=Vector<long long>(); v.push(10); v.push(20); v.push(30);
let s:long long=0;
for i in range(0,v.length()) { s=s+v.at(i); v.set(i,s); }
print(s); print(v.at(2));
""", "60\n60\n")
        expect(tmp, "vector break/continue proven", VECTOR + """
let v=Vector<long long>(); v.push(1); v.push(2); v.push(3); v.push(4);
let s:long long=0;
for i in range(0,v.length()) {
    if i==1 { continue; }
    if i==3 { break; }
    s=s+v.at(i);
}
print(s);
""", "4\n")
        expect(tmp, "nested range same vector", VECTOR + """
let v=Vector<long long>(); v.push(1); v.push(2); v.push(3);
let s:long long=0;
for i in range(0,v.length()) {
    for j in range(0,v.length()) { s=s+v.at(i)*v.at(j); }
}
print(s);
""", "36\n")
        expect(tmp, "native vector len", """
let a:long long[]=vector(1);
push(a,7); push(a,8); push(a,9);
let s:long long=0;
for i in range(0,len(a)) { s=s+a[i]; a[i]=s; }
print(s); print(a[2]);
""", "24\n24\n")
        expect(tmp, "string len", """
let t:string="hello";
let c:long long=0;
for i in range(0,len(t)) { c=c+(long long)t[i]; }
print(c);
""", "532\n")
        expect(tmp, "fixed array const range and index", """
let a:long long[4]=[1,2,3,4];
let s:long long=0;
for i in range(0,4) { s=s+a[i]; }
print(s); print(a[0]+a[3]);
""", "10\n5\n")
        expect(tmp, "storage_get range storage_count", """
class Bag {
    private storage:long long;
    public constructor() {self.storage=empty_storage();}
    public function push(x:long long):void {storage_push(x);}
    public const function sum():long long {
        let s:long long=0;
        for i in range(0,storage_count()) { s=s+storage_get(i); }
        return s;
    }
}
let b=Bag(); b.push(3); b.push(4); b.push(5);
print(b.sum());
""", "12\n")

        # IR: the proven at() is inlined in main with an
        # inbounds GEP and no at() call; the unproven form
        # keeps the call (and its guard inside at()).
        src = VECTOR + """
let v=Vector<long long>(); v.push(10); v.push(20);
let s:long long=0;
for i in range(0,v.length()) { s=s+v.at(i); }
print(s);
"""
        r = ir_of(tmp, src)
        main_ir = r.stdout.split("define i32 @main", 1)[-1].split("\ndefine ", 1)[0]
        check("proven at inlined in IR",
              r.returncode == 0 and "$$at(ptr" not in main_ir
              and "getelementptr inbounds" in main_ir,
              f"rc={r.returncode}")
        # Plain while with a nonneg constant init immediately
        # before the loop proves like the guarded form.
        src = VECTOR + """
let v=Vector<long long>(); v.push(10); v.push(20);
let s:long long=0;
let i:long long=0;
while i<v.length() { s=s+v.at(i); i=i+1; }
print(s);
"""
        r = ir_of(tmp, src)
        main_ir = r.stdout.split("define i32 @main", 1)[-1].split("\ndefine ", 1)[0]
        check("plain while init at inlined in IR",
              r.returncode == 0 and "$$at(ptr" not in main_ir
              and "getelementptr inbounds" in main_ir,
              f"rc={r.returncode}")
        # Init not immediately before the loop: at() still
        # inlines (vector tranche) but its bounds guard
        # (icmp uge -> panic) is retained in main.
        src = VECTOR + """
let v=Vector<long long>(); v.push(10); v.push(20);
let s:long long=0; let i:long long=0;
print(s);
while i<v.length() { s=s+v.at(i); i=i+1; }
print(s);
"""
        r = ir_of(tmp, src)
        main_ir = r.stdout.split("define i32 @main", 1)[-1].split("\ndefine ", 1)[0]
        check("plain while distant init keeps guard in IR",
              r.returncode == 0 and "icmp uge" in main_ir
              and "@nix.panic" in main_ir,
              f"rc={r.returncode}")

        # Unproven accesses still panic with exit 101.
        expect_panic(tmp, "oob at panics", VECTOR + """
let v=Vector<long long>(); v.push(10);
print(v.at(5));
""")
        expect_panic(tmp, "shrink in range loop panics", VECTOR + """
let v=Vector<long long>(); v.push(10); v.push(20); v.push(30);
for i in range(0,v.length()) { print(v.at(i)); let _x=v.pop(); }
""", "10\n20\n")
        expect_panic(tmp, "clear in range loop panics", VECTOR + """
let v=Vector<long long>(); v.push(10); v.push(20);
for i in range(0,v.length()) { print(v.at(i)); v.clear(); }
""", "10\n")
        expect_reject(tmp, "induction assignment rejected", VECTOR + """
let v=Vector<long long>(); v.push(10); v.push(20);
for i in range(0,v.length()) { i=i+5; print(v.at(i)); }
""", "assignment to const")
        expect_panic(tmp, "i+1 index not proven", VECTOR + """
let v=Vector<long long>(); v.push(10); v.push(20);
for i in range(0,v.length()) { print(v.at(i+1)); }
""", "20\n")
        expect_panic(tmp, "native oob panics", """
let a:long long[]=vector(1);
push(a,7);
print(a[3]);
""")
        expect_panic(tmp, "string oob panics", """
let t:string="hi";
print((long long)t[5]);
""")
        expect_panic(tmp, "fixed array oob panics", """
let a:long long[2]=[1,2];
let i:long long=5;
print(a[i]);
""")

        # Widened proofs: computed offsets and guarded while.
        expect(tmp, "range length-1 at i+1", VECTOR + """
let v=Vector<long long>(); v.push(10); v.push(20); v.push(30);
let s:long long=0;
for i in range(0,v.length()-1) { s=s+v.at(i+1)+v.at(i); }
print(s);
""", "80\n")
        expect(tmp, "range len-2 native i+2", """
let a:long long[]=vector(1);
push(a,7); push(a,8); push(a,9); push(a,10);
let s:long long=0;
for i in range(0,len(a)-2) { s=s+a[i+2]; }
print(s);
""", "19\n")
        expect(tmp, "range const fixed i+1", """
let a:long long[4]=[1,2,3,4];
let s:long long=0;
for i in range(0,3) { s=s+a[i+1]; }
print(s);
""", "9\n")
        expect(tmp, "while guarded at/set", VECTOR + """
let v=Vector<long long>(); v.push(10); v.push(20); v.push(30);
let s:long long=0; let i:long long=0;
while i>=0 && i<v.length() { s=s+v.at(i); v.set(i,s); i=i+1; }
print(s); print(v.at(2));
""", "60\n60\n")
        expect(tmp, "while guarded reversed string", """
let t:string="hello";
let c:long long=0; let i:long long=0;
while i<len(t) && 0<=i { c=c+(long long)t[i]; i=i+1; }
print(c);
""", "532\n")
        expect(tmp, "while guarded const fixed", """
let a:long long[4]=[1,2,3,4];
let s:long long=0; let i:long long=0;
while i>=0 && i<4 { s=s+a[i]; i=i+1; }
print(s);
""", "10\n")
        expect(tmp, "while guarded storage", """
class Bag {
    private storage:long long;
    public constructor() {self.storage=empty_storage();}
    public function push(x:long long):void {storage_push(x);}
    public const function sum():long long {
        let s:long long=0; let i:long long=0;
        while i>=0 && i<storage_count() {
            s=s+storage_get(i); i=i+1;
        }
        return s;
    }
}
let b=Bag(); b.push(3); b.push(4); b.push(5);
print(b.sum());
""", "12\n")
        expect(tmp, "plain while init at/set", VECTOR + """
let v=Vector<long long>(); v.push(10); v.push(20); v.push(30);
let s:long long=0; let i:long long=9;
i=0;
while i<v.length() { s=s+v.at(i); v.set(i,s); i=i+1; }
print(s); print(v.at(2));
""", "60\n60\n")
        expect(tmp, "plain while init const fixed", """
let a:long long[4]=[1,2,3,4];
let s:long long=0;
let i=0;
while i<4 { s=s+a[i]; i=i+1; }
print(s);
""", "10\n")
        expect_panic(tmp, "plain while conditional init panics",
                     VECTOR + """
let v=Vector<long long>(); v.push(10); v.push(20);
let i:long long=0-1;
if false { i=0; }
while i<v.length() { print(v.at(i)); i=i+1; }
""")
        expect_panic(tmp, "plain while string init panics", VECTOR + """
let v=Vector<long long>(); v.push(10); v.push(20);
let i:long long=0-1;
let t:string="i=0;";
while i<v.length() { print(v.at(i)); i=i+1; }
""")
        # IR: guarded while at() inlines like the range form.
        src = VECTOR + """
let v=Vector<long long>(); v.push(10); v.push(20);
let s:long long=0; let i:long long=0;
while i>=0 && i<v.length() { s=s+v.at(i); i=i+1; }
print(s);
"""
        r = ir_of(tmp, src)
        main_ir = r.stdout.split("define i32 @main", 1)[-1].split("\ndefine ", 1)[0]
        check("guarded while at inlined in IR",
              r.returncode == 0 and "$$at(ptr" not in main_ir
              and "getelementptr inbounds" in main_ir,
              f"rc={r.returncode}")
        # Closure in the body defeats the proof: at() inlines
        # but the bounds guard is retained in main.
        src = VECTOR + """
let v=Vector<long long>(); v.push(10); v.push(20);
let s:long long=0; let i:long long=0;
while i>=0 && i<v.length() {
    let f=closure [copy i:long long] ():long long { return i; };
    s=s+v.at(i)+f(); i=i+1;
}
print(s);
"""
        r = ir_of(tmp, src)
        main_ir = r.stdout.split("define i32 @main", 1)[-1].split("\ndefine ", 1)[0]
        check("closure in while body keeps guard in IR",
              r.returncode == 0 and "icmp uge" in main_ir
              and "@nix.panic" in main_ir,
              f"rc={r.returncode}")

        # Widened negatives: every one still panics 101.
        expect_panic(tmp, "range length+1 not proven", VECTOR + """
let v=Vector<long long>(); v.push(10); v.push(20);
for i in range(0,v.length()+1) { print(v.at(i)); }
""", "10\n20\n")
        expect_panic(tmp, "range len-1 i+2 not proven", VECTOR + """
let v=Vector<long long>(); v.push(10); v.push(20); v.push(30);
for i in range(0,v.length()-1) { print(v.at(i+2)); }
""", "30\n")
        expect_panic(tmp, "range const expr not proven", """
let a:long long[4]=[1,2,3,4];
for i in range(0,4+1) { print(a[i]); }
""", "1\n2\n3\n4\n")
        expect_panic(tmp, "while shrink in body panics", VECTOR + """
let v=Vector<long long>(); v.push(10); v.push(20); v.push(30);
let i:long long=0;
while i>=0 && i<v.length() {
    let _x=v.pop(); print(v.at(i)); i=i+1;
}
""", "10\n")
        expect_panic(tmp, "while access after increment panics",
                     VECTOR + """
let v=Vector<long long>(); v.push(10); v.push(20);
let i:long long=1;
while i>=0 && i<v.length() { i=i+1; print(v.at(i)); }
""")
        expect_panic(tmp, "while negative start panics", VECTOR + """
let v=Vector<long long>(); v.push(10); v.push(20);
let i:long long=0-1;
while i<v.length() { print(v.at(i)); i=i+1; }
""")
        expect_panic(tmp, "while nested loop increment panics",
                     VECTOR + """
let v=Vector<long long>(); v.push(10); v.push(20);
let i:long long=0;
while i>=0 && i<v.length() {
    while i<10 { print(v.at(i)); i=i+1; }
}
""", "10\n20\n")
        expect_panic(tmp, "computed shrink in range panics",
                     VECTOR + """
let v=Vector<long long>(); v.push(10); v.push(20); v.push(30);
for i in range(0,v.length()-1) {
    print(v.at(i+1)); let _x=v.pop();
}
""", "20\n")

        # Codegen tranche A: float clamp/wrap guard is a cold
        # branch (no select if-conversion), accumulator
        # self-recursion emits an internal clone, and both
        # keep exact semantics including overflow panics.
        src = """
let x:double=0.5; let i:long long=0;
while i<1000000 {
    x=x*1.0000001+0.0000001;
    if x>2.0 { x=x-1.0; }
    i=i+1;
}
print((long long)(x*1000000000000.0+0.5));
"""
        r = ir_of(tmp, src)
        check("float adjust cold branch in IR",
              r.returncode == 0 and
              'branch_weights", i32 1, i32 1000' in r.stdout,
              f"rc={r.returncode}")
        expect(tmp, "float adjust semantics", src, "657756368805\n")
        src = """
function fib(n:long long):long long {
    if n<2 { return n; }
    return fib(n-1)+fib(n-2);
}
print(fib(25));
"""
        r = ir_of(tmp, src)
        check("accumulator clone in IR",
              r.returncode == 0 and "@mini_fib$acc(" in r.stdout
              and "define internal i64 @mini_fib$acc(" in r.stdout,
              f"rc={r.returncode}")
        expect(tmp, "accumulator clone semantics", src, "75025\n")
        expect_panic(tmp, "accumulator clone overflow panics", """
function boom(n:long long):long long {
    if n<2 { return 9223372036854775807; }
    return boom(n-1)+boom(n-2);
}
print(boom(4));
""")

        # Edge joins: ownership diagnostics unchanged.
        expect_reject(tmp, "if join inconsistent consume", VECTOR + """
let v=Vector<long long>(); v.push(1);
if true { drop(v); }
print(v.length());
""", "inconsistent ownership across if branches")
        expect(tmp, "if join consume both arms", VECTOR + """
function f(c:bool):long long {
    let v=Vector<long long>(); v.push(1); v.push(2);
    if c { return v.pop(); } else { return v.pop(); }
}
print(f(true)+f(false));
""", "4\n")
        expect_reject(tmp, "loop consume outer rejected", VECTOR + """
let v=Vector<long long>(); v.push(1); v.push(2);
for i in range(0,2) { drop(v); print(i); }
""", "loop cannot consume")
        expect_reject(tmp, "switch join inconsistent", VECTOR + """
let v=Vector<long long>(); v.push(1);
switch 1 { case 1: { drop(v); } default: { print(0); } }
print(v.length());
""", "inconsistent ownership across switch cases")
        expect(tmp, "goto label same state", """
let s:long long=0;
label again;
s=s+1;
if s<3 { goto again; }
print(s);
""", "3\n")
        expect_reject(tmp, "goto crosses declaration", """
label top;
let x:long long=1;
print(x);
goto top;
""", "goto crosses a declaration")
        # Many locals + nested edges: capture-window restore
        # regression (segment offsets past a trimmed tail).
        locals_ = "\n".join(f"let a{i}:long long=x+{i};" for i in range(60))
        nested = "\n".join(f"if x>{i} {{ s=s+a{i%60}; }}" for i in range(30))
        expect(tmp, "many locals nested edges", f"""
function deep(x:long long):long long {{
{locals_}
let s:long long=0;
{nested}
for i in range(0,3) {{ switch i {{ case 0: {{s=s+1;}} default: {{s=s+2;}} }} }}
while s<0 {{ s=s+1; if s>10 {{ break; }} }}
return s;
}}
print(deep(3));
""", "17\n")

    print(f"bounds_elim: {checks} checks, {len(failures)} failures")
    for failure in failures:
        print("FAIL", failure)
    raise SystemExit(1 if failures else 0)

if __name__ == "__main__":
    main()
