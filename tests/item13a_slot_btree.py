#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Item 13 tranche A group 2: std/slotmap.nx + std/btree.nx.

Differential tests against Python oracles (exact SlotMap
slot/generation/dense-order model; sorted-dict model for
BTreeMap) over seeded random operations including
delete-heavy phases, stale-key ABA reuse, and range/rank/
select queries; unit coverage of split_off/merge/
append_checked (must-use Result, Err returns the map),
BTreeSet algebra, string/double/record keys, move-only
String values, NaN-key trap, frontend copy-out guard
rejections, and tape property tests via
std/testing_property.nx. Every run is heap-audited
(0 live blocks/bytes). Blood was not executed; these are
clean-room Nox semantics from BLOOD-MATRIX.md rows
slot_map/btree.
"""
import math
import resource
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DRIVER = str(ROOT / "nxc-self")
resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
checks = 0
failures = []


def check(name, ok, detail=""):
    global checks
    checks += 1
    if not ok:
        failures.append(f"{name}: {detail}")
        print(f"FAIL {name}: {detail}")


class Harness:
    def __init__(self, root):
        self.root = root
        self.src = root / "main.nx"
        self.exe = root / "app"

    def build(self, code, opt="-O2"):
        self.src.write_text(code)
        self.exe.unlink(missing_ok=True)
        return subprocess.run(
            [DRIVER, "build", str(self.src), opt, "--audit-heap",
             "-o", str(self.exe)],
            capture_output=True, text=True, timeout=120)

    def run_ok(self, name, code, opt="-O2"):
        built = self.build(code, opt)
        check(name + " build", built.returncode == 0,
              built.stdout + built.stderr)
        if built.returncode != 0:
            return ""
        ran = subprocess.run([str(self.exe)], capture_output=True,
                             text=True, timeout=120)
        check(name + " exit", ran.returncode == 0,
              f"rc={ran.returncode} {ran.stderr[:400]}")
        check(name + " heap", "0 live blocks, 0 live bytes"
              in ran.stderr, ran.stderr[:400])
        return ran.stdout

    def expect_lines(self, name, code, expected, opt="-O2"):
        out = self.run_ok(name, code, opt)
        check(name + " output", out == expected,
              f"got {out!r} want {expected!r}")

    def expect_reject(self, name, code, needle):
        built = self.build(code)
        combined = built.stdout + built.stderr
        check(name, built.returncode != 0 and needle in combined,
              f"rc={built.returncode} out={combined[:400]}")


SLOT_UNIT = r'''
import "std/slotmap.nx";
import "std/string.nx";
let m=SlotMap<long long>();
print(m.is_empty(),m.length(),m.slot_count(),m.validate());
let a=m.insert(10); let b=m.insert(20); let c=m.insert(30);
print(a.index,a.generation,b.index,c.index,m.length());
let gb=m.get(b); print(gb.unwrap(),m.contains(a),m.get_or(c,-1));
let nk=slot_key_null(); let gn=m.get(nk);
print(nk.is_null(),gn.is_none(),m.contains(SlotKey(99,1)),
      m.erase(SlotKey(0,99)),m.get_or(nk,-7));
print(m.remove(b),m.length(),m.validate(),m.vacant_count());
let d=m.insert(99);
let gb2=m.get(b); let gd=m.get(d);
print(d.index,d.generation,m.contains(b),gb2.is_none(),
      gd.unwrap(),m.erase(b));
let old=m.replace(a,11); let ga=m.get(a);
print(old.unwrap(),ga.unwrap(),m.validate(),a.generation);
print(m.update(c,31),m.get_or(c,-1),m.update(b,1));
let tc=m.take(c); print(tc.unwrap(),m.contains(c),m.length());
let ks=m.keys();
print(ks.length(),ks.at(0).index,ks.at(1).index,
      m.value_at(0),m.value_at(1));
m.reserve(1000);
let e=m.insert(7); print(e.index,e.generation,m.validate());
m.clear();
print(m.length(),m.contains(a),m.contains(d),m.contains(e),
      m.validate(),m.slot_count());
let f=m.insert(5); let gf=m.get(f);
print(f.index,f.generation,gf.unwrap(),m.validate());
let s=SlotMap<String>();
let k1=s.insert(String.from("one"));
let k2=s.insert(String.from("two"));
let k3=s.insert(String.from("three"));
let o=s.replace(k1,String.from("uno")); let os=o.take();
print(os.to_string(),s.length(),s.validate());
print(s.erase(k2),s.contains(k2));
let k4=s.insert(String.from("dos"));
print(k4.index,k4.generation,s.contains(k2));
let t=s.take(k4); let ts=t.take();
print(ts.to_string(),s.length());
s.clear(); print(s.is_empty(),s.validate(),s.contains(k1));
'''

SLOT_DIFF = r'''
import "std/slotmap.nx";
let m=SlotMap<long long>();
let history=Vector<SlotKey>();
let state:long long=987654321;
for op in range(0,20000) {
    state=(state*48271)%2147483647;
    let r=state%100;
    if history.length()==0 || r<40 {
        let key=m.insert(state);
        history.push(key);
        print("i",key.index,key.generation,m.length());
    } else {
        state=(state*48271)%2147483647;
        let key=history.at(state%history.length());
        if r<55 {
            print("e",m.erase(key),m.length());
        } else {
            if r<65 {
                let taken=m.take(key);
                if taken.is_none() {print("t",-1,m.length());}
                else {print("t",taken.unwrap(),m.length());}
            } else {
                if r<75 {
                    let old=m.replace(key,state);
                    if old.is_none() {print("r",-1,m.length());}
                    else {print("r",old.unwrap(),m.length());}
                } else {
                    if r<85 {
                        let got=m.get(key);
                        if got.is_none() {print("g",-1,m.length());}
                        else {print("g",got.unwrap(),m.length());}
                    } else {
                        print("c",m.contains(key),m.length());
                    }
                }
            }
        }
    }
    if op%4000==3999 {print("v",m.validate(),m.slot_count());}
}
print("v",m.validate(),m.slot_count(),m.vacant_count());
let ks=m.keys();
for i in range(0,ks.length()) {
    print("k",ks.at(i).index,ks.at(i).generation,m.value_at(i));
}
'''


def slot_diff_expected():
    state = 987654321
    generations = []
    dense = []          # slot per dense index
    dense_of = {}       # slot -> dense index or -1/-2
    free = []
    values = {}         # slot -> value
    history = []
    out = []

    def live(key):
        slot, gen = key
        return (0 <= slot < len(generations)
                and generations[slot] == gen
                and dense_of.get(slot, -1) >= 0)

    def finish_remove(slot, dense_idx):
        if dense_idx < len(dense):
            dense_of[dense[dense_idx]] = dense_idx
        dense_of[slot] = -1
        generations[slot] += 1
        free.append(slot)
        del values[slot]

    for op in range(20000):
        state = state * 48271 % 2147483647
        r = state % 100
        if not history or r < 40:
            if free:
                slot = free.pop()
            else:
                slot = len(generations)
                generations.append(1)
            dense_of[slot] = len(dense)
            dense.append(slot)
            values[slot] = state
            history.append((slot, generations[slot]))
            out.append(f"i {slot} {generations[slot]} {len(dense)}")
        else:
            state = state * 48271 % 2147483647
            key = history[state % len(history)]
            slot = key[0]
            if r < 55:
                if live(key):
                    idx = dense_of[slot]
                    dense[idx] = dense[-1]
                    dense.pop()
                    finish_remove(slot, idx)
                    out.append(f"e true {len(dense)}")
                else:
                    out.append(f"e false {len(dense)}")
            elif r < 65:
                if live(key):
                    idx = dense_of[slot]
                    value = values[slot]
                    dense[idx] = dense[-1]
                    dense.pop()
                    finish_remove(slot, idx)
                    out.append(f"t {value} {len(dense)}")
                else:
                    out.append(f"t -1 {len(dense)}")
            elif r < 75:
                if live(key):
                    idx = dense_of[slot]
                    old = values[slot]
                    # swap_remove + push: replaced slot goes last
                    moved = dense[-1]
                    dense[idx] = moved
                    dense_of[moved] = idx
                    dense[-1] = slot
                    dense_of[slot] = len(dense) - 1
                    values[slot] = state
                    out.append(f"r {old} {len(dense)}")
                else:
                    out.append(f"r -1 {len(dense)}")
            elif r < 85:
                if live(key):
                    out.append(f"g {values[slot]} {len(dense)}")
                else:
                    out.append(f"g -1 {len(dense)}")
            else:
                out.append(
                    f"c {str(live(key)).lower()} {len(dense)}")
        if op % 4000 == 3999:
            out.append(f"v true {len(generations)}")
    out.append(f"v true {len(generations)} {len(free)}")
    for slot in dense:
        out.append(f"k {slot} {generations[slot]} {values[slot]}")
    return "\n".join(out) + "\n"


BTREE_UNIT = r'''
import "std/btree.nx";
import "std/string.nx";
struct RevKey { rank:long long;
    const operator <(rhs:RevKey):bool {
        return self.rank>rhs.rank;
    }
    const operator !=(rhs:RevKey):bool {
        return self.rank!=rhs.rank;
    }
}
let m=BTreeMap<long long,long long>();
print(m.is_empty(),m.length(),m.height(),m.validate());
let f0=m.first_key(); print(f0.is_none());
for i in range(0,1000) {
    let key=(i*379)%1000;
    let old=m.insert(key,key*10);
    if old.is_some() {print("dup");}
}
print(m.length(),m.validate(),m.height(),m.node_count());
let ks=m.keys();
let sorted=true;
for i in range(1,ks.length()) {
    if ks.at(i-1)>=ks.at(i) {sorted=false;}
}
print(sorted,ks.at(0),ks.at(999),m.rank(500),
      m.range_count(100,200),m.range_count(200,100));
let s0=m.select(0); let s999=m.select(999);
let s1000=m.select(1000); let sneg=m.select(-1);
print(s0.unwrap(),s999.unwrap(),s1000.is_none(),sneg.is_none());
let rk=m.range_keys(995,2000);
print(rk.length(),rk.at(0),rk.at(4));
let cur=m.range_cursor(10,13);
print(cur.has_next(),cur.remaining());
while cur.has_next() {let k=cur.next(); print(k.unwrap());}
print(cur.remaining());
let old=m.insert(500,9999); print(old.unwrap(),m.get_or(500,-1));
print(m.put(500,5000),m.put(1001,1),m.length(),m.erase(1001));
let pf=m.pop_first(); let p1=pf.take();
let pl=m.pop_last(); let p2=pl.take();
print(p1.key,p1.value.unwrap(),p2.key,p2.value.unwrap(),
      m.length(),m.validate());
let tail=m.split_off(900);
print(m.length(),tail.length(),m.validate(),tail.validate());
let lf=m.last_key(); let ft=tail.first_key();
print(lf.unwrap(),ft.unwrap());
let appended=m.append_checked(move tail);
print(appended.is_ok(),appended.unwrap(),m.length(),
      m.validate());
let other=BTreeMap<long long,long long>();
let o1=other.insert(500,-5); let o2=other.insert(2000,7);
let rejected=m.append_checked(move other);
print(rejected.is_err());
let back=rejected.take_err();
print(back.length(),back.get_or(500,0),m.length(),
      m.get_or(500,0));
let replaced=m.merge(move back);
print(replaced,m.length(),m.get_or(500,0),m.get_or(2000,0),
      m.validate());
let big=BTreeMap<long long,long long>();
for i in range(0,20000) {let o=big.insert(i,i); }
print(big.length(),big.height(),big.validate());
for i in range(0,20000) {
    let key=19999-i;
    if !big.erase(key) {print("miss");}
    if i%5000==4999 {print(big.length(),big.validate());}
}
print(big.is_empty(),big.height(),big.validate());
let sm=BTreeMap<string,long long>();
let a1=sm.insert("banana",2); let a2=sm.insert("apple",1);
let a3=sm.insert("cherry",3); let a4=sm.insert("apple",9);
print(a4.unwrap(),sm.length(),sm.validate());
let sks=sm.keys(); print(sks.at(0),sks.at(1),sks.at(2),
      sm.rank("banana"),sm.range_count("b","d"));
let dm=BTreeMap<double,long long>();
let d1=dm.insert(1.5,15); let d2=dm.insert(-0.5,5);
let d3=dm.insert(0.0,0); let d4=dm.insert(-0.0,99);
print(d4.unwrap(),dm.length(),dm.get_or(0.0,-1),dm.validate());
let rm=BTreeMap<RevKey,long long>();
let r1=rm.insert(RevKey(1),10); let r2=rm.insert(RevKey(3),30);
let r3=rm.insert(RevKey(2),20);
let rks=rm.keys();
print(rks.at(0).rank,rks.at(1).rank,rks.at(2).rank,
      rm.validate());
let vm=BTreeMap<long long,String>();
for i in range(0,200) {
    let o=vm.insert(i,String.from("v"));
}
print(vm.length(),vm.validate());
for i in range(0,200) {
    if i%2==0 {let v=vm.take(i); let taken=v.take(); }
}
print(vm.length(),vm.validate(),vm.erase(1),vm.length());
vm.clear(); print(vm.is_empty(),vm.validate());
'''

BTREE_SET_UNIT = r'''
import "std/btree.nx";
let a=BTreeSet<long long>();
for i in range(0,50) {let added=a.insert(i*2); }
print(a.length(),a.insert(10),a.contains(98),a.contains(99),
      a.validate());
let b=BTreeSet<long long>();
for i in range(25,75) {let added=b.insert(i*2); }
print(a.union_with(move b),a.length(),a.validate());
let c=BTreeSet<long long>();
for i in range(0,200) {if i%3==0 {let added=c.insert(i);} }
print(a.intersect_with(move c),a.length(),a.validate());
let d=BTreeSet<long long>();
let d1=d.insert(0); let d2=d.insert(6); let d3=d.insert(999);
print(a.difference_with(move d),a.length(),a.validate());
let e=BTreeSet<long long>();
let ks=a.keys();
for i in range(0,ks.length()) {let added=e.insert(ks.at(i)); }
let sub=BTreeSet<long long>();
let s1=sub.insert(ks.at(0));
print(sub.is_subset(move e),a.length());
let tail=a.split_off(100);
print(a.length(),tail.length(),a.validate(),tail.validate());
let f=tail.first(); let l=a.last();
print(f.unwrap(),l.unwrap(),tail.rank(100000),
      tail.range_count(0,100000));
let pf=a.pop_first(); print(pf.unwrap(),a.length());
'''

BTREE_DIFF = r'''
import "std/btree.nx";
let m=BTreeMap<long long,long long>();
let state:long long=123456789;
for op in range(0,30000) {
    state=(state*48271)%2147483647;
    let r=state%100;
    let key=state%400;
    if op>=20000 {
        // Delete-heavy phase.
        if r<70 {
            let old=m.take(key);
            if old.is_none() {print("t",-1,m.length());}
            else {print("t",old.unwrap(),m.length());}
        } else {
            let old=m.insert(key,state);
            if old.is_none() {print("i",-1,m.length());}
            else {print("i",old.unwrap(),m.length());}
        }
    } else {
        if r<45 {
            let old=m.insert(key,state);
            if old.is_none() {print("i",-1,m.length());}
            else {print("i",old.unwrap(),m.length());}
        } else {
            if r<70 {
                let old=m.take(key);
                if old.is_none() {print("t",-1,m.length());}
                else {print("t",old.unwrap(),m.length());}
            } else {
                if r<80 {
                    print("g",m.get_or(key,-1),m.length());
                } else {
                    if r<90 {
                        let hi=key+state%50;
                        print("rc",m.range_count(key,hi),
                              m.length());
                    } else {
                        let idx=state%(m.length()+2);
                        let sel=m.select(idx);
                        if sel.is_none() {
                            print("rs",m.rank(key),-1);
                        } else {
                            print("rs",m.rank(key),sel.unwrap());
                        }
                    }
                }
            }
        }
    }
    if op%5000==4999 {
        print("v",m.validate(),m.height(),m.node_count());
        let ks=m.keys();
        for i in range(0,ks.length()) {
            print("k",ks.at(i),m.get_or(ks.at(i),-1));
        }
    }
}
print("v",m.validate(),m.height(),m.node_count(),m.length());
'''


def btree_diff_expected():
    state = 123456789
    model = {}
    out = []
    heights = []

    def snapshot():
        for key in sorted(model):
            out.append(f"k {key} {model[key]}")

    for op in range(30000):
        state = state * 48271 % 2147483647
        r = state % 100
        key = state % 400
        if op >= 20000:
            if r < 70:
                out.append(f"t {model.pop(key, -1)} {len(model)}")
            else:
                old = model.get(key, -1)
                model[key] = state
                out.append(f"i {old} {len(model)}")
        elif r < 45:
            old = model.get(key, -1)
            model[key] = state
            out.append(f"i {old} {len(model)}")
        elif r < 70:
            out.append(f"t {model.pop(key, -1)} {len(model)}")
        elif r < 80:
            out.append(f"g {model.get(key, -1)} {len(model)}")
        elif r < 90:
            hi = key + state % 50
            count = sum(1 for k in model if key <= k < hi)
            out.append(f"rc {count} {len(model)}")
        else:
            idx = state % (len(model) + 2)
            keys = sorted(model)
            rank = sum(1 for k in keys if k < key)
            sel = keys[idx] if idx < len(keys) else -1
            out.append(f"rs {rank} {sel}")
        if op % 5000 == 4999:
            out.append("v HEIGHT")
            snapshot()
    out.append("v FINAL")
    return out, len(model)


PROPERTY = r'''
import "std/testing_property.nx";
import "std/slotmap.nx";
import "std/btree.nx";

let btree_body:PropBody=closure (d:Draw):long long {
    let keys=d.vector_ints(0,60,-30,30);
    let m=BTreeMap<long long,long long>();
    for i in range(0,keys.length()) {
        let old=m.insert(keys.at(i),keys.at(i)*3);
    }
    if !m.validate() {return 11;}
    let ks=m.keys();
    for i in range(1,ks.length()) {
        if ks.at(i-1)>=ks.at(i) {return 12;}
    }
    for i in range(0,ks.length()) {
        if m.rank(ks.at(i))!=i {return 13;}
        let sel=m.select(i);
        if sel.is_none() || sel.unwrap()!=ks.at(i) {return 14;}
        if m.get_or(ks.at(i),-999)!=ks.at(i)*3 {return 15;}
    }
    if m.range_count(-10,10)!=
            m.rank(10)-m.rank(-10) {return 16;}
    let half=keys.length()/2;
    for i in range(0,half) {let gone=m.erase(keys.at(i));}
    if !m.validate() {return 17;}
    return 0;
};
let r1=prop_run(btree_body,4242,200);
print("btree-prop",r1.passed,r1.cases_run,r1.failure_code);

let slot_body:PropBody=closure (d:Draw):long long {
    let values=d.vector_ints(0,40,-1000,1000);
    let m=SlotMap<long long>();
    let issued=Vector<SlotKey>();
    for i in range(0,values.length()) {
        issued.push(m.insert(values.at(i)));
    }
    if !m.validate() {return 21;}
    for i in range(0,issued.length()) {
        if i%2==0 {
            if !m.erase(issued.at(i)) {return 22;}
        }
    }
    for i in range(0,issued.length()) {
        if i%2==0 && m.contains(issued.at(i)) {return 23;}
        if i%2==1 && !m.contains(issued.at(i)) {return 24;}
    }
    // Reuse freed slots; stale keys must stay rejected (ABA).
    for i in range(0,values.length()) {
        let key=m.insert(values.at(i)+7);
    }
    for i in range(0,issued.length()) {
        if i%2==0 && m.contains(issued.at(i)) {return 25;}
    }
    if !m.validate() {return 26;}
    return 0;
};
let r2=prop_run(slot_body,777,200);
print("slot-prop",r2.passed,r2.cases_run,r2.failure_code);
'''


def main():
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        shutil.copytree(ROOT / "std", root / "std",
                        ignore=shutil.ignore_patterns("*.o"))
        h = Harness(root)

        h.expect_lines("slot-unit", SLOT_UNIT, "\n".join([
            "true 0 0 true",
            "0 1 1 2 3",
            "20 true 30",
            "true true false false -7",
            "true 2 true 1",
            "1 2 false true 99 false",
            "10 11 true 1",
            "true 31 false",
            "31 false 2",
            "2 1 0 99 11",
            "2 2 true",
            "0 false false false true 3",
            "2 3 5 true",
            "one 3 true",
            "true false",
            "1 2 false",
            "dos 2",
            "true true false",
        ]) + "\n")

        expected = slot_diff_expected()
        for opt in ("-O0", "-O2"):
            out = h.run_ok(f"slot-diff{opt}", SLOT_DIFF, opt)
            check(f"slot-diff{opt} oracle", out == expected,
                  "first divergence: " + next(
                      (f"{a!r} != {b!r}" for a, b in zip(
                          out.splitlines(),
                          expected.splitlines()) if a != b),
                      f"line counts {len(out.splitlines())} vs "
                      f"{len(expected.splitlines())}"))

        out = h.run_ok("btree-unit", BTREE_UNIT)
        lines = out.splitlines()
        check("btree-unit lines", len(lines) == 33,
              f"{len(lines)} lines: {lines}")
        if len(lines) == 33:
            check("btree-unit empty", lines[0] == "true 0 0 true",
                  lines[0])
            check("btree-unit first-none", lines[1] == "true",
                  lines[1])
            parts = lines[2].split()
            check("btree-unit 1000", parts[0] == "1000"
                  and parts[1] == "true"
                  and 2 <= int(parts[2]) <= 4
                  and 60 <= int(parts[3]) <= 220, lines[2])
            check("btree-unit order/rank",
                  lines[3] == "true 0 999 500 100 0", lines[3])
            check("btree-unit select",
                  lines[4] == "0 999 true true", lines[4])
            check("btree-unit range",
                  lines[5] == "5 995 999", lines[5])
            check("btree-unit cursor",
                  lines[6:11] == ["true 3", "10", "11", "12", "0"],
                  str(lines[6:11]))
            check("btree-unit replace",
                  lines[11] == "5000 9999", lines[11])
            check("btree-unit put/erase",
                  lines[12] == "false true 1001 true", lines[12])
            check("btree-unit pop",
                  lines[13] == "0 0 999 9990 998 true", lines[13])
            check("btree-unit split",
                  lines[14] == "899 99 true true", lines[14])
            check("btree-unit split bounds",
                  lines[15] == "899 900", lines[15])
            check("btree-unit append",
                  lines[16] == "true 99 998 true", lines[16])
            check("btree-unit append err",
                  lines[17] == "true", lines[17])
            check("btree-unit err returns map",
                  lines[18] == "2 -5 998 5000", lines[18])
            check("btree-unit merge",
                  lines[19] == "1 999 -5 7 true", lines[19])
            parts = lines[20].split()
            check("btree-unit 20000", parts[0] == "20000"
                  and int(parts[1]) <= 6 and parts[2] == "true",
                  lines[20])
            check("btree-unit delete-all",
                  lines[21:26] == ["15000 true", "10000 true",
                                    "5000 true", "0 true",
                                    "true 0 true"],
                  str(lines[21:26]))
            check("btree-unit string keys",
                  lines[26] == "1 3 true"
                  and lines[27] == "apple banana cherry 1 2",
                  str(lines[26:28]))
            check("btree-unit double keys",
                  lines[28] == "0 3 99 true", lines[28])
            check("btree-unit record keys",
                  lines[29] == "3 2 1 true", lines[29])
            check("btree-unit move-only values",
                  lines[30] == "200 true"
                  and lines[31] == "100 true true 99"
                  and lines[32] == "true true",
                  str(lines[30:33]))

        out = h.run_ok("btree-set", BTREE_SET_UNIT)
        check("btree-set output", out == "\n".join([
            "50 false true false true",
            "25 75 true",
            "50 25 true",
            "2 23 true",
            "true 23",
            "15 8 true true",
            "102 96 8 8",
            "12 14",
        ]) + "\n", repr(out))

        expected_lines, final_len = btree_diff_expected()
        for opt in ("-O0", "-O2"):
            out = h.run_ok(f"btree-diff{opt}", BTREE_DIFF, opt)
            actual = out.splitlines()
            ok = len(actual) == len(expected_lines)
            detail = f"lines {len(actual)} vs {len(expected_lines)}"
            if ok:
                for i, (a, e) in enumerate(zip(actual,
                                               expected_lines)):
                    if e == "v HEIGHT":
                        parts = a.split()
                        if not (parts[0] == "v"
                                and parts[1] == "true"
                                and 0 <= int(parts[2]) <= 5
                                and int(parts[3]) >= 0):
                            ok, detail = False, f"line {i}: {a}"
                            break
                    elif e == "v FINAL":
                        parts = a.split()
                        if not (parts[0] == "v"
                                and parts[1] == "true"
                                and int(parts[4]) == final_len):
                            ok, detail = False, f"line {i}: {a}"
                            break
                    elif a != e:
                        ok, detail = False, f"line {i}: {a} != {e}"
                        break
            check(f"btree-diff{opt} oracle", ok, detail)

        h.expect_lines("property", PROPERTY,
                       "btree-prop true 200 0\n"
                       "slot-prop true 200 0\n")

        # NaN key traps instead of corrupting order.
        built = h.build(
            'import "std/btree.nx";\n'
            'let m=BTreeMap<double,long long>();\n'
            'let o=m.insert(0.0/0.0,1);\nprint(m.length());\n')
        check("nan build", built.returncode == 0,
              built.stdout + built.stderr)
        if built.returncode == 0:
            ran = subprocess.run([str(h.exe)], capture_output=True,
                                 text=True, timeout=60)
            check("nan trap", ran.returncode == 101
                  and "NaN" in ran.stderr,
                  f"rc={ran.returncode} {ran.stderr[:300]}")

        # Frontend copy-out guard: move-only get/remove calls
        # rejected; bool and owned-String keys rejected;
        # discarded must-use Result rejected.
        h.expect_reject(
            "reject slotmap get move-only",
            'import "std/slotmap.nx";\nimport "std/string.nx";\n'
            'let m=SlotMap<String>();\n'
            'let k=m.insert(String.from("x"));\n'
            'let g=m.get(k);\nprint(g.is_some());\n',
            "copies a move-only")
        h.expect_reject(
            "reject btree remove move-only",
            'import "std/btree.nx";\nimport "std/string.nx";\n'
            'let m=BTreeMap<long long,String>();\n'
            'let o=m.insert(1,String.from("x"));\n'
            'print(m.remove(1));\n',
            "copies a move-only")
        h.expect_reject(
            "reject bool key",
            'import "std/btree.nx";\n'
            'let m=BTreeMap<bool,long long>();\n'
            'let o=m.insert(true,1);\nprint(m.length());\n',
            "invalid operator")
        h.expect_reject(
            "reject String key",
            'import "std/btree.nx";\nimport "std/string.nx";\n'
            'let m=BTreeMap<String,long long>();\n'
            'let o=m.insert(String.from("x"),1);\n'
            'print(m.length());\n',
            "move-only")
        h.expect_reject(
            "reject discarded append Result",
            'import "std/btree.nx";\n'
            'let m=BTreeMap<long long,long long>();\n'
            'let o=BTreeMap<long long,long long>();\n'
            'm.append_checked(move o);\nprint(m.length());\n',
            "must")

    print(f"item13a_slot_btree: {checks} checks, "
          f"{len(failures)} failures")
    if failures:
        for failure in failures:
            print("FAIL", failure)
        return 1
    print("item13a_slot_btree: PASS")
    return 0


if __name__ == "__main__":
    sys.exit(main())
