#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""P3 sort tranche: run detection for Vector.sort.

Segments of 256+ (bootstrap/frontend_vector.nx) first take
one adjacent-pair scan: an already-ascending segment
(equal included) is finished, a descending segment is
reversed in place, and the scan bails to the existing
pdqsort-class partition as soon as both directions are
violated. NaN floats bail to the normal path. Not stable
(reversing a descending segment reverses equal runs).

Standalone: python3 tests/p3_sort.py
(NXC env overrides the compiler, as in tests/p2_runtime.py;
not wired into the Makefile by this tranche.)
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

# Monotonic and near-monotonic patterns x sizes straddling
# the run threshold (256) and partition thresholds. The
# program self-checks sorted order plus sum/xor checksums
# (permutation preservation). Patterns: ascending,
# descending, equal, ascending equal-runs, descending
# equal-runs, mostly-ascending with outliers,
# mostly-descending with outliers, organ-pipe, random,
# sawtooth, ascending then one drop at the end,
# descending then one rise at the end.
PATTERNS = V + """
function fill_value(pat:long long,i:long long,n:long long,
        state:long long):long long {
    if pat==0 {return i;}
    if pat==1 {return n-i;}
    if pat==2 {return 42;}
    if pat==3 {return i/7;}
    if pat==4 {return (n-i)/7;}
    if pat==5 {if i%97==0 {return n-i;} return i;}
    if pat==6 {if i%97==0 {return i;} return n-i;}
    if pat==7 {if i<n/2 {return i;} return n-i;}
    if pat==8 {return state%1000000;}
    if pat==9 {return i%1000;}
    if pat==10 {if i==n-1 {return -1;} return i;}
    if i==n-1 {return n+1;} return n-i;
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
let sizes=[0,1,2,3,23,24,25,63,64,65,127,128,191,192,
    255,256,257,258,319,320,383,384,511,512,513,1000,
    4099,10007,100000];
let pat:long long=0;
while pat<12 {
    let si:long long=0;
    while si<sizes.length() {
        total_bad=total_bad+check_case(pat,sizes.at(si));
        cases=cases+1;si=si+1;
    }
    pat=pat+1;
}
print(cases,total_bad);
"""

# Exact reference comparison at 5000 elements (above the
# run threshold): the program prints the sorted values,
# Python compares against sorted() of the same sequence.
EXACT = V + """
let mode:long long=%MODE%;
let n:long long=5000;
let v=Vector<long long>();
v.reserve(n);
let i:long long=0;
while i<n {
    let val:long long=0;
    if mode==0 {val=i/3;}
    if mode==1 {val=(n-i)/3;}
    if mode==2 {if i%50==0 {val=n-i;} else {val=i;}}
    if mode==3 {if i<n/2 {val=i;} else {val=n-i;}}
    v.push(val);i=i+1;
}
v.sort();
i=0;
while i<n {print(v.at(i));i=i+1;}
"""

def exact_expected(mode):
    n = 5000
    vals = []
    for i in range(n):
        if mode == 0: vals.append(i // 3)
        elif mode == 1: vals.append((n - i) // 3)
        elif mode == 2: vals.append(n - i if i % 50 == 0 else i)
        else: vals.append(i if i < n // 2 else n - i)
    return "".join(f"{x}\n" for x in sorted(vals))

# Element types through the run path: descending/ascending
# int, unsigned, double (plus NaN permutation preservation:
# NaN order is unspecified, count and sum must survive),
# string ascending/descending/equal, sort_descending on
# ascending and descending input, empty/singleton edges.
TYPES = V + """
let w=Vector<int>();
let i:long long=0;
while i<50000 {w.push((int)(50000-i));i=i+1;}
w.sort();
let bad:long long=0;i=1;
while i<50000 {if w.at(i)<w.at(i-1) {bad=bad+1;} i=i+1;}
print(bad,w.at(0),w.at(49999));
w.sort_descending();
bad=0;i=1;
while i<50000 {if w.at(i)>w.at(i-1) {bad=bad+1;} i=i+1;}
print(bad,w.at(0),w.at(49999));
w.sort();
print(w.at(0),w.at(49999));
let u=Vector<unsigned int>();
i=0;
while i<50000 {u.push((unsigned int)(i/5));i=i+1;}
u.sort();
bad=0;i=1;
while i<50000 {if u.at(i)<u.at(i-1) {bad=bad+1;} i=i+1;}
print(bad,u.at(0),u.at(49999));
let d=Vector<double>();
i=0;
while i<50000 {d.push((double)(50000-i)/8.0);i=i+1;}
d.sort();
bad=0;i=1;
while i<50000 {if d.at(i)<d.at(i-1) {bad=bad+1;} i=i+1;}
print(bad,d.at(0),d.at(49999));
let e=Vector<double>();
let nan=0.0/0.0;
i=0;
while i<1000 {if i%100==0 {e.push(nan);} else {e.push((double)(1000-i));} i=i+1;}
e.sort();
let nans:long long=0;let sum:double=0.0;i=0;
while i<1000 {if e.at(i)!=e.at(i) {nans=nans+1;} else {sum=sum+e.at(i);} i=i+1;}
print(nans,sum,e.length());
let s=Vector<string>();
i=0;
while i<5000 {if i<2500 {s.push("pear");} else {s.push("apple");} i=i+1;}
s.sort();
print(s.at(0),s.at(2499),s.at(2500),s.at(4999));
s.sort();
print(s.at(0),s.at(4999));
s.sort_descending();
print(s.at(0),s.at(4999));
let q=Vector<string>();
i=0;
while i<5000 {q.push("same");i=i+1;}
q.sort();
print(q.at(0),q.at(4999),q.length());
let z=Vector<long long>();
z.sort();z.sort_descending();
print(z.length());
z.push(7);z.sort();
print(z.at(0));
"""

def main():
    tmp = Path(tempfile.mkdtemp(prefix="p3-sort-"))
    shutil.copytree(ROOT / "std", tmp / "std",
                    ignore=shutil.ignore_patterns("*.o", "nx_host"))
    try:
        expect(tmp, "patterns x sizes", PATTERNS, "348 0\n")
        for mode in range(4):
            expect(tmp, f"exact reference mode {mode}",
                   EXACT.replace("%MODE%", str(mode)),
                   exact_expected(mode))
        expect(tmp, "types", TYPES,
               "0 1 50000\n0 50000 1\n1 50000\n"
               "0 0 9999\n0 0.125 6250\n10 495000 1000\n"
               "apple apple pear pear\napple pear\n"
               "pear apple\nsame same 5000\n0\n7\n")
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    print(f"p3_sort: {checks - len(failures)}/{checks} checks passed")
    for f in failures:
        print("FAIL", f)
    return 1 if failures else 0

if __name__ == "__main__":
    raise SystemExit(main())
