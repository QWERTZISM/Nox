#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""P2 sort tranche: branchless block partition.

Vector.sort (bootstrap/frontend_vector.nx): scalar segments
of 256+ partition pdqsort-style -- pivot element swapped to
the front, 64-element blocks scanned from both ends into
offset buffers without data-dependent branches, wrong-side
pairs swapped, <=128-element remainder finished with
bounded Hoare scan, pivot excluded from both sides.
Monotonic-sampled segments (sorted/reverse/equal) and
smaller segments and string/record/bool elements keep
Hoare, which is faster where its branches predict; a
repeated pivot still takes the Bentley-McIlroy fat
partition; insertion under 24, pattern-breaking shuffle,
heapsort past the depth limit. Not stable.

Standalone: python3 tests/p2_sort.py (not wired into the
Makefile by this tranche; integration does that).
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

def build_run(tmp, name, src, timeout=120):
    p = tmp / "t.nx"; p.write_text(src)
    exe = tmp / "tbin"
    if exe.exists(): exe.unlink()
    r = subprocess.run([FRONTEND, "build", str(p), "-O2", "-o", str(exe)],
                       capture_output=True, text=True, timeout=180, cwd=ROOT)
    if r.returncode != 0:
        check(name, False, f"build rejected: {(r.stdout + r.stderr)[:400]}")
        return None
    q = subprocess.run([str(exe)], capture_output=True, text=True,
                       timeout=timeout)
    if q.returncode != 0:
        check(name, False, f"rc={q.returncode} err={q.stderr[:300]!r}")
        return None
    return q.stdout

def expect(tmp, name, src, stdout, timeout=120):
    out = build_run(tmp, name, src, timeout)
    if out is not None:
        check(name, out == stdout, f"out={out!r} want {stdout!r}")

V = 'import "std/vector.nx";\n'

# Patterns x sizes straddling insertion (24), block (256),
# ninther (512) and block-remainder boundaries. The program
# self-checks sorted order plus sum/xor checksums
# (permutation preservation). Patterns: random, sorted,
# reverse, organ-pipe, equal, sawtooth, few-unique, binary,
# mostly-sorted with outliers, quadratic residues.
PATTERNS = V + """
function fill_value(pat:long long,i:long long,n:long long,
        state:long long):long long {
    if pat==0 {return state%1000000;}
    if pat==1 {return i;}
    if pat==2 {return n-i;}
    if pat==3 {if i<n/2 {return i;} return n-i;}
    if pat==4 {return 42;}
    if pat==5 {return i%1000;}
    if pat==6 {return state%10;}
    if pat==7 {return i%2;}
    if pat==8 {if i%97==0 {return n-i;} return i;}
    return (n/2-i)*(n/2-i)%100003;
}
function check_case(pat:long long,n:long long):long long {
    let v=Vector<long long>();
    v.reserve(n);
    let state:long long=12345+pat*777+n;
    let sum:long long=0;let xorsum:long long=0;
    let i:long long=0;
    while i<n {
        state=(state*1103515245+12345)&2147483647;
        let val=fill_value(pat,i,n,state);
        v.push(val);sum=sum+val;xorsum=xorsum^val;i=i+1;
    }
    v.sort();
    let bad:long long=0;let sum2:long long=0;let xor2:long long=0;
    i=0;
    while i<n {
        if i>0 && v.at(i)<v.at(i-1) {bad=bad+1;}
        sum2=sum2+v.at(i);xor2=xor2^v.at(i);i=i+1;
    }
    if sum!=sum2 || xorsum!=xor2 {bad=bad+1000;}
    if v.length()!=n {bad=bad+10000;}
    return bad;
}
let total_bad:long long=0;let cases:long long=0;
let sizes=[0,1,2,3,15,16,23,24,25,63,64,65,100,127,128,129,
    191,192,255,256,257,319,320,383,384,385,511,512,513,
    1000,4099,10007,100000];
let pat:long long=0;
while pat<10 {
    let si:long long=0;
    while si<sizes.length() {
        total_bad=total_bad+check_case(pat,sizes.at(si));
        cases=cases+1;si=si+1;
    }
    pat=pat+1;
}
print(cases,total_bad);
"""

# Adversarial patterns at 1M (same fill/check, one size).
BIG = PATTERNS.replace(
    """let sizes=[0,1,2,3,15,16,23,24,25,63,64,65,100,127,128,129,
    191,192,255,256,257,319,320,383,384,385,511,512,513,
    1000,4099,10007,100000];""",
    "let sizes=[1000000];")

# Exact reference comparison: the program prints the sorted
# values, Python compares against sorted() of the same
# generated sequence (not just checksums).
EXACT = V + """
let mode:long long=%MODE%;
let n:long long=5000;
let v=Vector<long long>();
v.reserve(n);
let state:long long=987654321;
let i:long long=0;
while i<n {
    state=(state*1103515245+12345)&2147483647;
    let val:long long=0;
    if mode==0 {val=state%1000000;}
    if mode==1 {val=state%7;}
    if mode==2 {val=i%97;}
    if mode==3 {val=state%2000-1000;}
    v.push(val);i=i+1;
}
v.sort();
i=0;
while i<n {print(v.at(i));i=i+1;}
"""

def exact_expected(mode):
    state = 987654321
    vals = []
    for i in range(5000):
        state = (state * 1103515245 + 12345) & 2147483647
        if mode == 0: vals.append(state % 1000000)
        elif mode == 1: vals.append(state % 7)
        elif mode == 2: vals.append(i % 97)
        else: vals.append(state % 2000 - 1000)
    return "".join(f"{x}\n" for x in sorted(vals))

# Element types through the block path (int, unsigned,
# double, descending) and the Hoare path (string), at sizes
# above the block threshold, plus empty/singleton edges.
TYPES = V + """
let w=Vector<int>();
let x:long long=99;let i:long long=0;
while i<100000 {
    x=(x*1103515245+12345)&2147483647;
    w.push((int)(x%200000-100000));i=i+1;
}
w.sort();
let bad:long long=0;i=1;
while i<100000 {if w.at(i)<w.at(i-1) {bad=bad+1;} i=i+1;}
print(bad,w.at(0)>=-100000,w.at(99999)<100000);
w.sort_descending();
bad=0;i=1;
while i<100000 {if w.at(i)>w.at(i-1) {bad=bad+1;} i=i+1;}
print(bad);
let u=Vector<unsigned int>();
x=7;i=0;
while i<50000 {
    x=(x*1103515245+12345)&2147483647;
    u.push((unsigned int)(x%1000));i=i+1;
}
u.sort();
bad=0;i=1;
while i<50000 {if u.at(i)<u.at(i-1) {bad=bad+1;} i=i+1;}
print(bad,u.at(0),u.at(49999)<1000);
let d=Vector<double>();
x=123;i=0;
while i<50000 {
    x=(x*1103515245+12345)&2147483647;
    d.push((double)(x%10000)/8.0-500.0);i=i+1;
}
d.sort();
bad=0;i=1;
while i<50000 {if d.at(i)<d.at(i-1) {bad=bad+1;} i=i+1;}
print(bad,d.at(0)>=-500.0,d.at(49999)<750.0);
let s=Vector<string>();
i=0;
while i<5000 {
    if i%5==0 {s.push("pear");}
    if i%5==1 {s.push("apple");}
    if i%5==2 {s.push("kiwi");}
    if i%5==3 {s.push("");}
    if i%5==4 {s.push("banana");}
    i=i+1;
}
s.sort();
print(s.at(0)=="",s.at(1000),s.at(4999));
s.sort();
print(s.at(1000),s.at(4999));
let e=Vector<long long>();
e.sort();e.sort_descending();
print(e.length());
e.push(7);e.sort();
print(e.at(0));
"""

def main():
    tmp = Path(tempfile.mkdtemp(prefix="p2-sort-"))
    shutil.copytree(ROOT / "std", tmp / "std",
                    ignore=shutil.ignore_patterns("*.o", "nx_host"))
    try:
        expect(tmp, "patterns x sizes", PATTERNS, "330 0\n")
        expect(tmp, "adversarial 1M", BIG, "10 0\n", timeout=180)
        for mode in range(4):
            expect(tmp, f"exact reference mode {mode}",
                   EXACT.replace("%MODE%", str(mode)),
                   exact_expected(mode))
        expect(tmp, "types", TYPES,
               "0 true true\n0\n0 0 true\n0 true true\n"
               "true apple pear\napple pear\n0\n7\n")
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    print(f"p2_sort: {checks - len(failures)}/{checks} checks passed")
    for f in failures:
        print("FAIL", f)
    return 1 if failures else 0

if __name__ == "__main__":
    raise SystemExit(main())
