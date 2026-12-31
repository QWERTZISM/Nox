#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""P4 tranche A: small-sort networks, bool/record sort,
StringMap move-only values.

Vector.sort (bootstrap/frontend_vector.nx +
frontend_bounds.nx): scalar/bool segments of 2..12 sort by
branchless Batcher odd-even mergesort networks, 13..23 by
network-12 plus insertion tail, with a monotonic 3-sample
keeping insertion for sorted small segments; string/record
segments keep insertion. Vector<bool> gt was signed i1
(true == -1), so bool sort was inverted; it is unsigned
now (false < true). Records may define ordered comparison
operators returning bool (previously only ==/!= could),
so Vector<Record> sorts through operator >.

StringMap<V> (std/string_map.nx) accepts move-only V:
put/take transfer, remove/clear/replacement/destructor
destroy, and the copy-out operations (get/get_or/value_at
and _text forms) are rejected at the call site for
move-only V. Not stable, as before.

Standalone: python3 tests/p4_sort_stringmap.py
(NXC env overrides the compiler; wired into make test
at P4 integration.)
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

def build(tmp, name, src):
    p = tmp / "t.nx"; p.write_text(src)
    exe = tmp / "tbin"
    if exe.exists(): exe.unlink()
    r = subprocess.run([FRONTEND, "build", str(p), "-O2",
                        "-o", str(exe)],
                       capture_output=True, text=True,
                       timeout=180, cwd=ROOT)
    return r, exe

def expect(tmp, name, src, stdout, timeout=120):
    r, exe = build(tmp, name, src)
    if r.returncode != 0:
        check(name, False,
              f"build rejected: {(r.stdout + r.stderr)[:400]}")
        return
    q = subprocess.run([str(exe)], capture_output=True,
                       text=True, timeout=timeout)
    check(name, q.returncode == 0 and q.stdout == stdout,
          f"rc={q.returncode} out={q.stdout!r} "
          f"want {stdout!r} err={q.stderr[:200]!r}")

def expect_reject(tmp, name, src, needle):
    r, _ = build(tmp, name, src)
    out = r.stdout + r.stderr
    check(name, r.returncode != 0 and needle in out,
          f"rc={r.returncode} out={out[:300]!r}")

V = 'import "std/vector.nx";\n'
SM = 'import "std/string_map.nx";\n'

# Every binary pattern for n=2..12 (0-1 principle: a
# comparator network that sorts all binary inputs sorts
# all inputs), plus random/sorted/descending/equal trials
# for n=0..24 straddling the network (12), tail (13..23)
# and partition (24) boundaries. Self-checks sorted order
# plus sum/xor checksums (permutation preservation).
SMALL = V + """
let bad:long long=0;let cases:long long=0;
for n in range(2,13) {
    let total:long long=1;
    for i in range(0,n) {total=total*2;}
    for mask in range(0,total) {
        let v=Vector<long long>();
        let ones:long long=0;
        for i in range(0,n) {
            let bit=(mask>>i)&1;
            v.push(bit);ones=ones+bit;
        }
        v.sort();
        for i in range(1,n) {
            if v.at(i)<v.at(i-1) {bad=bad+1;}
        }
        cases=cases+1;
        let ones2:long long=0;
        for i in range(0,n) {ones2=ones2+v.at(i);}
        if ones!=ones2 {bad=bad+1000;}
    }
}
print(cases,bad);
let state:long long=1234567;
for n in range(0,25) {
    for trial in range(0,200) {
        let v=Vector<long long>();
        let sum:long long=0;let xorsum:long long=0;
        for i in range(0,n) {
            state=(state*1103515245+12345)&2147483647;
            let val:long long=0;
            if trial%4==0 {val=state%1000-500;}
            if trial%4==1 {val=i;}
            if trial%4==2 {val=n-i;}
            if trial%4==3 {val=7;}
            v.push(val);sum=sum+val;xorsum=xorsum^val;
        }
        v.sort();
        for i in range(1,n) {
            if v.at(i)<v.at(i-1) {bad=bad+1;}
        }
        cases=cases+1;
        let sum2:long long=0;let xor2:long long=0;
        for i in range(0,n) {
            sum2=sum2+v.at(i);xor2=xor2^v.at(i);
        }
        if sum!=sum2 || xorsum!=xor2 {bad=bad+1000;}
        v.sort_descending();
        for i in range(1,n) {
            if v.at(i)>v.at(i-1) {bad=bad+1;}
        }
    }
}
print(cases,bad);
"""

# Exact reference comparison for n=13..23 (network+tail)
# and n=24 (partition): printed sorted values vs Python.
EXACT = V + """
let n:long long=%N%;
let v=Vector<long long>();
let state:long long=987654321;
for i in range(0,n) {
    state=(state*1103515245+12345)&2147483647;
    v.push(state%10000);
}
v.sort();
for i in range(0,n) {print(v.at(i));}
"""

def exact_expected(n):
    state = 987654321
    vals = []
    for _ in range(n):
        state = (state * 1103515245 + 12345) & 2147483647
        vals.append(state % 10000)
    return "".join(f"{x}\n" for x in sorted(vals))

# Element types through the small paths: int, unsigned,
# double, string (insertion), plus a larger segment of
# each so partition/run paths still agree.
TYPES = V + """
let w=Vector<int>();
for i in range(0,20) {w.push((int)(20-i));}
w.sort();print(w.at(0),w.at(19));
let u=Vector<unsigned int>();
for i in range(0,20) {u.push((unsigned int)(20-i));}
u.sort();print(u.at(0),u.at(19));
let d=Vector<double>();
for i in range(0,20) {d.push((double)(20-i)/4.0);}
d.sort();print(d.at(0),d.at(19));
let s=Vector<string>();
s.push("pear");s.push("apple");s.push("fig");s.push("apple");
s.sort();print(s.at(0),s.at(1),s.at(2),s.at(3));
s.sort_descending();print(s.at(0),s.at(3));
let big=Vector<long long>();
for i in range(0,5000) {big.push((i*37)%5000);}
big.sort();
let bad:long long=0;
for i in range(1,5000) {
    if big.at(i)<big.at(i-1) {bad=bad+1;}
}
print(bad,big.at(0),big.at(4999));
"""

# Bool: false < true at every size, ascending and
# descending, index/count/remove_value, large segments
# (Hoare/fat/run paths) with exact true counts.
BOOL = V + """
let bad:long long=0;let cases:long long=0;
for n in range(0,301) {
    let v=Vector<bool>();
    let trues:long long=0;
    for i in range(0,n) {
        let b=(i*7+n)%3==0;
        v.push(b);if b {trues=trues+1;}
    }
    v.sort();cases=cases+1;
    let trues2:long long=0;
    for i in range(0,n) {
        if v.at(i) {trues2=trues2+1;}
        if i>0 && v.at(i-1) && !v.at(i) {bad=bad+1;}
    }
    if trues!=trues2 {bad=bad+1000;}
    if n>0 && trues<n && v.at(0) {bad=bad+10000;}
    if n>0 && trues>0 && !v.at(n-1) {bad=bad+100000;}
    v.sort_descending();
    for i in range(1,n) {
        if !v.at(i-1) && v.at(i) {bad=bad+1;}
    }
}
print(cases,bad);
let v=Vector<bool>();
v.push(true);v.push(false);v.push(true);
v.push(false);v.push(false);
v.sort();
for i in range(0,5) {print(v.at(i));}
print(v.index(true),v.count(true),v.count(false));
print(v.remove_value(true),v.length(),v.count(true));
let big=Vector<bool>();
for i in range(0,100000) {big.push(i%2==0);}
big.sort();
print(big.at(0),big.at(49999),big.at(50000),big.at(99999));
big.sort_descending();
print(big.at(0),big.at(49999),big.at(50000),big.at(99999));
"""

# Records: ordered operators returning bool, direct use,
# sort at small (insertion) and large (partition/run)
# sizes, sort_descending, index/count/remove_value.
RECORD = V + """
struct Item {
    key:long long;
    tag:long long;
    const operator >(rhs:Item):bool {
        return self.key>rhs.key;}
    const operator <(rhs:Item):bool {
        return self.key<rhs.key;}
    const operator >=(rhs:Item):bool {
        return self.key>=rhs.key;}
    const operator <=(rhs:Item):bool {
        return self.key<=rhs.key;}
    const operator ==(rhs:Item):bool {
        return self.key==rhs.key;}
    const operator !=(rhs:Item):bool {
        return self.key!=rhs.key;}
}
let a=Item(3,0);let b=Item(5,1);
print(a<b,a>b,a<=b,a>=b,a==b,a!=b,b>a);
let bad:long long=0;
for n in range(0,40) {
    let v=Vector<Item>();
    let sum:long long=0;
    for i in range(0,n) {
        let key=(i*37+n*11)%40;
        v.push(Item(key,i));sum=sum+key;
    }
    v.sort();
    let sum2:long long=0;let prev:long long=-1;
    for i in range(0,n) {
        let item=v.at(i);sum2=sum2+item.key;
        if item.key<prev {bad=bad+1;}
        prev=item.key;
    }
    if sum!=sum2 {bad=bad+1000;}
}
print(bad);
let v=Vector<Item>();
for i in range(0,5000) {v.push(Item((i*37)%5000,i));}
v.sort();
bad=0;let prev:long long=-1;
for i in range(0,5000) {
    let item=v.at(i);
    if item.key<prev {bad=bad+1;}
    prev=item.key;
}
let first=v.at(0);let last=v.at(4999);
print(bad,first.key,last.key);
print(v.count(Item(50,0)),v.index(Item(50,0))>=0);
v.sort_descending();
first=v.at(0);last=v.at(4999);
print(first.key,last.key);
let w=Vector<Item>();
w.push(Item(2,0));w.push(Item(1,1));w.push(Item(2,2));
w.sort();
let w0=w.at(0);let w2=w.at(2);
print(w0.key,w2.key,w.count(Item(2,0)));
print(w.remove_value(Item(1,0)),w.length());
"""

# StringMap<String>: transfer in/out, replacement,
# remove/clear destroy, owned+text keys, empty/NUL keys,
# churn with compaction, copyable V still copy-out.
STRINGMAP = SM + """
let m=StringMap<String>();
print(m.is_empty());
print(m.put(String.from("red"),String.from("crimson")));
print(m.put_text("blue",String.from("azure")));
print(m.put(String.from("red"),String.from("scarlet")));
print(m.length(),m.contains_text("red"));
print(m.contains(String.from("green")));
let got=m.take_text("red");let val=got.take();
print(val.to_string(),m.length());
let got2=m.take(String.from("blue"));let val2=got2.take();
print(val2.to_string(),m.is_empty());
let miss=m.take_text("red");print(miss.is_none());
print(m.put_text("x",String.from("one")));
print(m.put_text("y",String.from("two")));
print(m.remove_text("x"),m.remove(String.from("y")));
print(m.is_empty(),m.remove_text("x"));
let e=String();
print(m.put(move e,String.from("empty-key")));
let nul=String();nul.append_byte(97);nul.append_byte(0);
nul.append_byte(98);
print(m.put(nul.clone(),String.from("nul-key")));
let ng=m.take(move nul);let nv=ng.take();
print(nv.to_string());
let eg=m.take_text("");let ev=eg.take();
print(ev.to_string(),m.is_empty());
for i in range(0,2000) {
    let key=String.from("key-");key.append_i64(i);
    let value=String.from("value-");value.append_i64(i);
    m.put(move key,move value);
}
print(m.length());
for i in range(0,1990) {
    let key=String.from("key-");key.append_i64(i);
    m.remove(move key);
}
print(m.length());
let last=m.take_text("key-1999");let lv=last.take();
print(lv.to_string());
m.clear();print(m.length(),m.stored_key_bytes());
let c=StringMap<long long>();
c.put_text("a",41);
let cv=c.get_text("a");print(cv.unwrap()+1);
print(c.get_or_text("b",7),c.value_at(0));
"""

def main():
    tmp = Path(tempfile.mkdtemp(prefix="p4-sort-sm-"))
    shutil.copytree(ROOT / "std", tmp / "std",
                    ignore=shutil.ignore_patterns("*.o",
                                                  "nx_host"))
    try:
        # cases: sum 2^n n=2..12 = 8188; +25*200 = 13188
        expect(tmp, "small networks binary+trials", SMALL,
               "8188 0\n13188 0\n")
        for n in (13, 16, 20, 23, 24):
            expect(tmp, f"exact reference n={n}",
                   EXACT.replace("%N%", str(n)),
                   exact_expected(n))
        expect(tmp, "types", TYPES,
               "1 20\n1 20\n0.25 5\napple apple fig pear\n"
               "pear apple\n0 0 4999\n")
        expect(tmp, "bool sort", BOOL,
               "301 0\nfalse\nfalse\nfalse\ntrue\ntrue\n"
               "3 2 3\ntrue 4 1\nfalse false true true\n"
               "true true false false\n")
        expect(tmp, "record operator sort", RECORD,
               "true false true false false true true\n"
               "0\n0 0 4999\n1 true\n4999 0\n1 2 2\ntrue 2\n")
        expect(tmp, "stringmap move-only values", STRINGMAP,
               "true\ntrue\ntrue\nfalse\n2 true\nfalse\n"
               "scarlet 1\nazure true\ntrue\ntrue\ntrue\n"
               "true true\ntrue false\ntrue\ntrue\n"
               "nul-key\nempty-key true\n2000\n10\n"
               "value-1999\n0 0\n42\n7 41\n")
        # Copy-out of a move-only value stays rejected.
        for name, call in [
                ("get", 'let v=m.get(String.from("a"));'),
                ("get_text", 'let v=m.get_text("a");'),
                ("get_or",
                 'let v=m.get_or(String.from("a"),'
                 'String.from("x"));'),
                ("get_or_text",
                 'let v=m.get_or_text("a",String.from("x"));'),
                ("value_at", 'let v=m.value_at(0);')]:
            expect_reject(
                tmp, f"stringmap copy-out {name} rejected",
                SM + 'let m=StringMap<String>();'
                     'm.put_text("a",String.from("v"));' + call,
                "move-only")
        # Record sort without operator > is rejected, and
        # an ordered operator must return bool.
        expect_reject(tmp, "record sort without operator >",
                      V + "struct P {x:long long;"
                          "const operator ==(rhs:P):bool "
                          "{return self.x==rhs.x;}}"
                          "let v=Vector<P>();v.push(P(1));"
                          "v.sort();",
                      "no comparison operator")
        expect_reject(tmp, "ordered operator returns bool",
                      "struct P {x:long long;"
                      "const operator >(rhs:P):P "
                      "{return rhs;}}"
                      "let p=P(1);print(p.x);",
                      "wrong operator signature")
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    print(f"p4_sort_stringmap: "
          f"{checks - len(failures)}/{checks} checks passed")
    for f in failures:
        print("FAIL", f)
    return 1 if failures else 0

if __name__ == "__main__":
    raise SystemExit(main())
