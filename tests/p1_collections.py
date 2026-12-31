#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""P1 collections tranche: HashMap probe/remove + sort.

HashMap (std/hashmap.nx): power-of-two mask with triangular
probing, tombstone removal with single-slot repair (no O(n)
rebuild per delete), tombstone reuse on insert, same-size
rehash to clear tombstones, shrink at 1/8 occupancy,
reserve(). Iteration order is dense insertion order except
removal swaps the last entry into the hole (observable, not
a stability guarantee). Sort (bootstrap/frontend_vector.nx):
mid/ninther pivot, Hoare partition with Bentley-
McIlroy fat partition on a repeated pivot (equal block
excluded from both sides), shift insertion under 24, pattern-breaking shuffle after unbalanced
partitions, heapsort past the depth limit. Not stable.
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

def expect(tmp, name, src, stdout):
    p = tmp / "t.nx"; p.write_text(src)
    exe = tmp / "tbin"
    if exe.exists(): exe.unlink()
    r = subprocess.run([FRONTEND, "build", str(p), "-O2", "-o", str(exe)],
                       capture_output=True, text=True, timeout=120, cwd=ROOT)
    if r.returncode != 0:
        check(name, False, f"build rejected: {(r.stdout + r.stderr)[:400]}")
        return
    q = subprocess.run([str(exe)], capture_output=True, text=True, timeout=60)
    check(name, q.returncode == 0 and q.stdout == stdout,
          f"rc={q.returncode} out={q.stdout!r} err={q.stderr[:300]!r} "
          f"want {stdout!r}")

V = 'import "std/vector.nx";\n'
H = 'import "std/hashmap.nx";\n'

# Sort correctness across patterns and sizes straddling the
# insertion threshold (24), ninther threshold (128) and
# partition boundaries. The Nox program self-checks sorted
# order plus sum/xor checksums (permutation preservation).
SORT_PATTERNS = V + """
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
let sizes=[0,1,2,3,15,16,23,24,25,63,100,127,128,129,255,1000,10007];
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

SORT_TYPES = V + """
let s=Vector<string>();
s.push("pear");s.push("apple");s.push("kiwi");s.push("apple");
s.push("");s.push("banana");
s.sort();
let i:long long=0;
while i<s.length() {print(s.at(i));i=i+1;}
s.sort_descending();
print(s.at(0),s.at(s.length()-1));
let d=Vector<double>();
d.push(2.5);d.push(-1.0);d.push(0.0);d.push(2.5);d.push(100.25);
d.sort();
print(d.at(0),d.at(2),d.at(4));
let u=Vector<unsigned int>();
u.push(4000000000);u.push(3);u.push(17);u.push(3);
u.sort();
print(u.at(0),u.at(3));
let w=Vector<int>();
let x:long long=99;
i=0;
while i<5000 {
    x=(x*1103515245+12345)&2147483647;
    w.push((int)(x%2000-1000));i=i+1;
}
w.sort();
let bad:long long=0;i=1;
while i<5000 {if w.at(i)<w.at(i-1) {bad=bad+1;} i=i+1;}
print(bad,w.at(0)>=0-1000,w.at(4999)<1000);
let e=Vector<long long>();
e.sort();e.sort_descending();
print(e.length());
e.push(7);e.sort();
print(e.at(0));
"""

# HashMap churn model: deterministic op mix checked inside
# Nox against an independent dense-array model is overkill;
# instead python computes the expected transcript for the
# same op stream (put/remove/take/get_or/length + final
# iteration sum, which is order-independent).
def hash_model_expected():
    m = {}
    state = 471
    out = []
    for _ in range(20000):
        state = state * 48271 % 2147483647
        k = (state % 211 - 105) * 1024
        op = state % 6
        if op == 0:
            out.append(str(m.pop(k, None) is not None).lower())
        elif op == 1:
            out.append(str(m.get(k, -1)))
        elif op == 2:
            v = m.pop(k, None)
            out.append(str(-1 if v is None else v))
        else:
            out.append(str(k not in m).lower())
            m[k] = state
        out.append(str(len(m)))
    out.append(str(sum(m.values())))
    out.append(str(sum(m.keys())))
    return "\n".join(out) + "\n"

HASH_MODEL = H + """
let m=HashMap<long long,long long>();
let state:long long=471;
let i:long long=0;
while i<20000 {
    state=(state*48271)%2147483647;
    let k=(state%211-105)*1024;
    let op=state%6;
    if op==0 {print(m.remove(k));}
    else {if op==1 {print(m.get_or(k,-1));}
    else {if op==2 {let t=m.take(k);print(t.unwrap_or(-1));}
    else {print(m.put(k,state));}}}
    print(m.length());
    i=i+1;
}
let total:long long=0;let ktotal:long long=0;
let it=m.indices();
while it.has_next() {
    let pos=it.next();
    ktotal=ktotal+m.key_at(pos);
    total=total+m.value_at(pos);
}
print(total);
print(ktotal);
"""

HASH_CHURN = H + """
let m=HashMap<long long,long long>();
m.reserve(50000);
let i:long long=0;
while i<50000 {m.put(i,i*2);i=i+1;}
print(m.length(),m.get_or(49999,-1));
i=0;let removed:long long=0;
while i<50000 {if m.remove(i) {removed=removed+1;} i=i+2;}
print(removed,m.length(),m.contains(2),m.contains(3));
i=0;
while i<50000 {m.put(i,i*3);i=i+2;}
print(m.length(),m.get_or(4,-1),m.get_or(5,-1));
let round:long long=0;
while round<10 {
    i=0;
    while i<50000 {m.remove(i);i=i+1;}
    print(m.length(),m.is_empty());
    i=0;
    while i<50000 {m.put(i,i+round);i=i+1;}
    round=round+1;
}
print(m.length(),m.get_or(49999,-1));
m.clear();
print(m.length(),m.is_empty(),m.get_or(1,-1));
m.put(9,90);
print(m.length(),m.get_or(9,-1),m.remove(9),m.remove(9));
print(m.length());
m.put(9,91);
print(m.get_or(9,-1));
"""

HASH_STRING = H + """
import "std/string.nx";
let m=HashMap<string,long long>();
let i:long long=0;
while i<20000 {
    let k=String.from("key");
    k.append_i64(i);
    m.put(k.to_string(),i);
    i=i+1;
}
print(m.length());
i=0;let removed:long long=0;
while i<20000 {
    let k=String.from("key");
    k.append_i64(i);
    if m.remove(k.to_string()) {removed=removed+1;}
    i=i+3;
}
print(removed,m.length());
let s:long long=0;i=0;
while i<20000 {
    let k=String.from("key");
    k.append_i64(i);
    s=s+m.get_or(k.to_string(),-1);
    i=i+1;
}
print(s);
let mv=HashMap<string,String>();
mv.put("a",String.from("one"));
mv.put("b",String.from("two"));
mv.put("c",String.from("three"));
let got=mv.take("b");
let val=got.take();
print(val.to_string(),mv.length());
let got2=mv.take("a");
let val2=got2.take();
print(val2.to_string(),mv.length());
mv.put("d",String.from("four"));
let got3=mv.take("c");
let val3=got3.take();
print(val3.to_string(),mv.length());
let got4=mv.take("d");
let val4=got4.take();
print(val4.to_string(),mv.is_empty());
"""

def hash_string_expected():
    removed = len(range(0, 20000, 3))
    s = sum(i for i in range(20000) if i % 3 != 0) - removed
    return (f"20000\n{removed} {20000-removed}\n{s}\n"
            "two 2\none 1\nthree 1\nfour true\n")

with tempfile.TemporaryDirectory() as td:
    tmp = Path(td)
    shutil.copytree(ROOT / "std", tmp / "std",
                    ignore=shutil.ignore_patterns("*.o", "nx_host"))
    expect(tmp, "sort patterns x sizes", SORT_PATTERNS, "170 0\n")
    expect(tmp, "sort types", SORT_TYPES,
           "\napple\napple\nbanana\nkiwi\npear\n"
           "pear \n-1 2.5 100.25\n3 4000000000\n"
           "0 true true\n0\n7\n")
    expect(tmp, "hashmap model 20k ops", HASH_MODEL,
           hash_model_expected())
    expect(tmp, "hashmap churn/reserve/clear", HASH_CHURN,
           "50000 99998\n25000 25000 false true\n"
           "50000 12 10\n" + "0 true\n" * 10 +
           "50000 50008\n0 true -1\n1 90 true false\n0\n91\n")
    expect(tmp, "hashmap string keys + move-only take",
           HASH_STRING, hash_string_expected())

if failures:
    for f in failures:
        print("FAIL", f)
    raise SystemExit(1)
print(checks, "p1_collections checks passed")
