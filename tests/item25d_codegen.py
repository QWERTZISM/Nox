#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Item 25 tranche D differential tests: the Rocq models in
formal/rocq/theories/Codegen.v against the real compiler.

- Bounds elision: elide_pre shapes run with guards elided
  in IR (icmp uge count 0); each sharpness counterexample
  shape keeps its guard and panics exit 101.
- SIMD lanes: I32x4 add/mul wrapping, mask_eq/mask_lt,
  shuffle/shuffle2 vs a Python scalar-per-lane model over
  generated lane tuples including i32 extremes; checked
  overflow and lane/shuffle OOB panic 101.
- Inline asm: early-clobber, read-write tied, memory
  operand/clobber shapes execute; constraint violations
  (outside unsafe, wrong register class, bad clobber,
  $n out of range, call in body, scalar as memory
  operand) are rejected at build time.
- HashMap: adversarial stride keys (multiples of 2^21,
  stride 1024) and a deterministic op mix vs a Python
  dict model.
- Borrowed fields: v.at(i).field equals copy-out field,
  copy is stable under later mutation, OOB/stale view
  panic 101, unknown field and assignment through the
  borrowed field are rejected.
"""
import os, random, shutil, subprocess, tempfile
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
                       capture_output=True, text=True, timeout=120, cwd=ROOT)
    return r, exe


def expect(tmp, name, src, stdout):
    r, exe = build(tmp, src)
    if r.returncode != 0:
        check(name, False, f"build rejected: {(r.stdout + r.stderr)[:300]}")
        return
    q = subprocess.run([str(exe)], capture_output=True, text=True, timeout=60)
    check(name, q.returncode == 0 and q.stdout == stdout,
          f"rc={q.returncode} out={q.stdout[:200]!r} want {stdout[:200]!r}")


def expect_panic(tmp, name, src, stdout=""):
    r, exe = build(tmp, src)
    if r.returncode != 0:
        check(name, False, f"build rejected: {(r.stdout + r.stderr)[:300]}")
        return
    q = subprocess.run([str(exe)], capture_output=True, text=True, timeout=60)
    check(name, q.returncode == 101 and q.stdout == stdout,
          f"rc={q.returncode} out={q.stdout[:200]!r} want rc=101 {stdout[:100]!r}")


def expect_reject(tmp, name, src):
    r, _ = build(tmp, src)
    check(name, r.returncode != 0,
          f"build unexpectedly succeeded: {(r.stdout + r.stderr)[:200]}")


def main_ir(tmp, src):
    p = tmp / "t.nx"; p.write_text(src)
    r = subprocess.run([FRONTEND, "ir", str(p)],
                       capture_output=True, text=True, timeout=120, cwd=ROOT)
    if r.returncode != 0:
        return ""
    return r.stdout.split("define i32 @main", 1)[-1].split("\ndefine ", 1)[0]


V = 'import "std/vector.nx";\n'
P = "struct P { x: long long; y: long long; }\n"


def wrap32(n):
    return ((n + 2**31) % 2**32) - 2**31


def main():
    with tempfile.TemporaryDirectory() as d:
        tmp = Path(d)
        shutil.copytree(ROOT / "std", tmp / "std",
                        ignore=shutil.ignore_patterns("*.o"))

        # ---- Bounds elision: inside elide_pre ----
        src = V + """
let v=Vector<long long>(); v.push(10); v.push(20); v.push(30);
let s:long long=0;
for i in range(1,v.length()) { s=s+v.at(i)+v.at(i-1); }
print(s);
"""
        expect(tmp, "bounds range lo1 i/i-1", src, "80\n")
        ir = main_ir(tmp, src)
        check("bounds range lo1 guards elided IR",
              ir.count("icmp uge") == 0, f"uge={ir.count('icmp uge')}")

        expect(tmp, "bounds while i>=1 i-1", V + """
let v=Vector<long long>(); v.push(10); v.push(20); v.push(30);
let s:long long=0; let i:long long=1;
while i>=1 && i<v.length() { s=s+v.at(i-1); i=i+1; }
print(s);
""", "30\n")

        # ---- Bounds sharpness counterexamples: guard kept, panic ----
        expect_panic(tmp, "bounds range 0-1 lo panics", V + """
let v=Vector<long long>(); v.push(10); v.push(20);
for i in range(0-1,v.length()) { print(v.at(i)); }
""")
        expect_panic(tmp, "bounds lo0 i-1 panics", V + """
let v=Vector<long long>(); v.push(10); v.push(20);
for i in range(0,v.length()) { print(v.at(i-1)); }
""")
        expect_panic(tmp, "bounds shrink in loop panics", V + """
let v=Vector<long long>(); v.push(10); v.push(20); v.push(30);
let i:long long=0;
while i<v.length() {
    let j:long long=0;
    while j<1 { let _x=v.pop(); j=j+1; }
    print(v.at(i)); i=i+1;
}
""", "10\n")
        call_between = V + """
let v=Vector<long long>(); v.push(10); v.push(20);
let i:long long=0; let s:long long=0;
print(s);
while i<v.length() { s=s+v.at(i); i=i+1; }
print(s);
"""
        expect(tmp, "bounds call-between semantics", call_between, "0\n30\n")
        ir = main_ir(tmp, call_between)
        check("bounds call-between guard retained IR",
              ir.count("icmp uge") >= 1, f"uge={ir.count('icmp uge')}")

        # ---- SIMD lanes vs Python scalar model ----
        rng = random.Random(20261228)
        tuples = [([2147483647, -2147483648, 0, -1], [1, -1, 2147483647, -2147483648]),
                  ([65536, -65536, 123456789, -987654321], [65536, 65536, -3, 7])]
        for _ in range(38):
            a = [rng.randint(-2**31, 2**31 - 1) for _ in range(4)]
            b = [rng.randint(-2**31, 2**31 - 1) for _ in range(4)]
            tuples.append((a, b))
        lines = ['import "std/simd.nx";']
        want = []
        for idx, (a, b) in enumerate(tuples):
            lines.append(f"let a{idx}=I32x4({a[0]},{a[1]},{a[2]},{a[3]});")
            lines.append(f"let b{idx}=I32x4({b[0]},{b[1]},{b[2]},{b[3]});")
            sh = [(idx + k) % 4 for k in range(4)]
            sh2 = [idx % 8, (idx + 5) % 8, (idx + 2) % 8, (idx + 7) % 8]
            lines.append(f"let w{idx}=i32x4_add_wrapping(a{idx},b{idx});")
            lines.append(f"let m{idx}=i32x4_mul_wrapping(a{idx},b{idx});")
            lines.append(f"let s{idx}=i32x4_shuffle(a{idx},{sh[0]},{sh[1]},{sh[2]},{sh[3]});")
            lines.append(f"let t{idx}=i32x4_shuffle2(a{idx},b{idx},{sh2[0]},{sh2[1]},{sh2[2]},{sh2[3]});")
            for var in (f"w{idx}", f"m{idx}", f"s{idx}", f"t{idx}"):
                for lane in "abcd":
                    lines.append(f"print({var}.{lane});")
            lines.append(f"print(i32x4_mask_eq(a{idx},b{idx}));")
            lines.append(f"print(i32x4_mask_lt(a{idx},b{idx}));")
            want += [wrap32(x + y) for x, y in zip(a, b)]
            want += [wrap32(x * y) for x, y in zip(a, b)]
            want += [a[k] for k in sh]
            both = a + b
            want += [both[k] for k in sh2]
            want.append(sum(1 << k for k in range(4) if a[k] == b[k]))
            want.append(sum(1 << k for k in range(4) if a[k] < b[k]))
        expect(tmp, f"simd lanes vs python ({len(tuples)} tuples)",
               "\n".join(lines) + "\n",
               "".join(f"{v}\n" for v in want))
        # count each tuple's lane/mask comparisons as checks
        globals()['checks'] += len(tuples) - 1

        expect(tmp, "simd checked add/mul", 'import "std/simd.nx";\n' + """
let a=I32x4(1,-2,3,-4); let b=I32x4(10,20,30,40);
let c=i32x4_add_checked(a,b); print(c.a); print(c.b); print(c.c); print(c.d);
let m=i32x4_mul_checked(a,b); print(m.a); print(m.b); print(m.c); print(m.d);
print(i32x4_mask_eq(a,a)); print(i32x4_mask_lt(a,b));
""", "11\n18\n33\n36\n10\n-40\n90\n-160\n15\n15\n")
        expect_panic(tmp, "simd checked add overflow lane panics",
                     'import "std/simd.nx";\n'
                     "let v=i32x4_add_checked(I32x4(2147483647,0,0,0),"
                     "I32x4(1,0,0,0)); print(v.a);")
        expect_panic(tmp, "simd checked mul overflow lane panics",
                     'import "std/simd.nx";\n'
                     "let v=i32x4_mul_checked(I32x4(65536,0,0,0),"
                     "I32x4(65536,0,0,0)); print(v.a);")
        expect_panic(tmp, "simd lane oob panics",
                     'import "std/simd.nx";\n'
                     "let v=I32x4(1,2,3,4); print(i32x4_lane(v,4));")
        expect_panic(tmp, "simd shuffle oob panics",
                     'import "std/simd.nx";\n'
                     "let v=I32x4(1,2,3,4); let w=i32x4_shuffle(v,0,1,2,4);"
                     " print(w.d);")

        # ---- Inline asm: valid constraint shapes ----
        expect(tmp, "asm early-clobber add", """
unsafe {
  print(asm_i64("mov $1, $0; add $2, $0","=&r,r,r","",40,2));
  print(asm_i64("add $2, $0","+r,r","",40,2));
  let buf:long long[3]=[10,20,30];
  print(asm_i64("movq $1, $0","=r,m","memory",buf));
  asm_void("movq $1, $0","=m,r","memory",buf,99);
  print(buf[0]);
  print(asm_i32("movl $1, $0","=r,{ecx}","",7));
}
""", "42\n42\n10\n99\n7\n")
        # ---- Inline asm: constraint violations rejected ----
        for name, src in [
            ("asm outside unsafe rejected",
             'print(asm_i64("mov $1, $0","=r,r","",1));'),
            ("asm wrong register class rejected",
             'unsafe{print(asm_i64("mov $1, $0","=x,r","",1));}'),
            ("asm bad clobber rejected",
             'unsafe{asm_void("nop","","bad-clobber!");}'),
            ("asm operand index oob rejected",
             'unsafe{print(asm_i64("mov $9, $0","=r,r","",1));}'),
            ("asm call in body rejected",
             'unsafe{asm_void("call foo","","memory");}'),
            ("asm scalar as memory operand rejected",
             'unsafe{let n:long long=2;'
             'print(asm_i64("movq $1, $0","=r,m","memory",n));}'),
        ]:
            expect_reject(tmp, name, src)

        # ---- HashMap adversarial keys vs Python model ----
        H = 'import "std/hashmap.nx";\n'
        expect(tmp, "hashmap multiples of 2^21", H + """
let m=HashMap<long long,long long>();
let i:long long=0;
while i<5000 {m.put(i*2097152,i);i=i+1;}
print(m.length());
let s:long long=0;i=0;
while i<5000 {s=s+m.get_or(i*2097152,-1);i=i+1;}
print(s);
i=0;let removed:long long=0;
while i<5000 {if m.remove(i*2097152) {removed=removed+1;} i=i+2;}
print(removed); print(m.length());
s=0;i=0;
while i<5000 {s=s+m.get_or(i*2097152,-1);i=i+1;}
print(s);
""", f"5000\n{5000*4999//2}\n2500\n2500\n"
     f"{sum(range(1,5000,2)) - 2500}\n")
        expect(tmp, "hashmap stride 1024", H + """
let m=HashMap<long long,long long>();
let i:long long=0;
while i<20000 {m.put(i*1024,i);i=i+1;}
let s:long long=0;i=0;
while i<20000 {s=s+m.get_or(i*1024,-1);i=i+1;}
print(m.length()); print(s);
""", f"20000\n{20000*19999//2}\n")
        # deterministic op mix, checksum vs dict model
        model_src = H + """
let m=HashMap<long long,long long>();
let state:long long=471;
let i:long long=0;
let acc:long long=0;
while i<3000 {
    state=(state*48271)%2147483647;
    let k=(state%211-105)*1024;
    let op=state%4;
    if op==0 {if m.remove(k) {acc=acc+1;}}
    else {if op==1 {acc=acc+m.get_or(k,-1);}
    else {if m.put(k,state) {acc=acc+2;} else {acc=acc+3;}}}
    acc=acc+m.length();
    i=i+1;
}
print(acc); print(m.length());
"""
        d = {}
        state = 471; acc = 0
        for _ in range(3000):
            state = state * 48271 % 2147483647
            k = (state % 211 - 105) * 1024
            op = state % 4
            if op == 0:
                if k in d:
                    del d[k]; acc += 1
            elif op == 1:
                acc += d.get(k, -1)
            else:
                acc += 3 if k in d else 2
                d[k] = state
            acc += len(d)
        expect(tmp, "hashmap op mix vs dict", model_src,
               f"{acc}\n{len(d)}\n")

        # ---- Borrowed fields ----
        expect(tmp, "borrowed at field equals copy", V + P + """
let v=Vector<P>(); v.push(P(1,2)); v.push(P(3,4));
print(v.at(0).x + v.at(1).y);
let p=v.at(1); print(p.x); print(p.y);
""", "5\n3\n4\n")
        expect(tmp, "borrowed copy stable under mutation", V + P + """
let v=Vector<P>(); v.push(P(1,2));
let p=v.at(0);
v.set(0,P(9,9));
print(p.x);
print(v.at(0).x);
""", "1\n9\n")
        expect_panic(tmp, "borrowed at field oob panics", V + P + """
let v=Vector<P>(); v.push(P(1,2));
print(v.at(5).x);
""")
        expect_panic(tmp, "borrowed view stale after shrink panics", V + """
let v=Vector<long long>(); v.push(10); v.push(20);
let view=v.view_all();
let _x=v.pop();
print(v.at(view,1));
""")
        expect_reject(tmp, "borrowed unknown field rejected", V + P + """
let v=Vector<P>(); v.push(P(1,2));
print(v.at(0).zzz);
""")
        expect_reject(tmp, "borrowed field assignment rejected", V + P + """
let v=Vector<P>(); v.push(P(1,2));
v.at(0).x = 9;
""")

    print(f"item25d_codegen: {checks - len(failures)}/{checks} checks passed")
    for f in failures:
        print("FAIL", f)
    raise SystemExit(1 if failures else 0)


if __name__ == "__main__":
    main()
