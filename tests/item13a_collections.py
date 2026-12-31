#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Item 13 tranche A group 1: Set/algebra, generic heap,
BitSet (std/set.nx, std/heap.nx, std/bitset.nx).

Differential tests: seeded random operation streams
are executed by a compiled Nox program (./nxc-self
build --audit-heap, 0 live blocks asserted) and the
full printed trace is compared line-for-line with a
Python oracle (set with dense-order mirroring,
heapq, Python int bits with a length model). Plus
tape property tests via std/testing_property.nx,
scripted edge/error/move-only cases, bits_* helpers
against Python, and compile-rejection checks
(must-use Result, move-only BinaryHeap element,
non-hashable Set element).
"""
import heapq
import random
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
checks = 0
failures = []


def check(name, ok, detail=""):
    global checks
    checks += 1
    if not ok:
        failures.append(f"{name}: {detail}")
        print(f"FAIL {name}: {detail}")


def run_program(tmp, name, code, expected_lines):
    src = tmp / f"{name}.nx"
    exe = tmp / f"{name}.bin"
    src.write_text(code)
    build = subprocess.run(
        [str(ROOT / "nxc-self"), "build", str(src),
         "--audit-heap", "-O2", "-o", str(exe)],
        capture_output=True, text=True, timeout=120, cwd=tmp)
    check(f"{name} builds", build.returncode == 0,
          build.stdout + build.stderr)
    if build.returncode != 0:
        return
    run = subprocess.run([str(exe)], capture_output=True,
                         text=True, timeout=60, cwd=tmp)
    check(f"{name} exits 0", run.returncode == 0,
          run.stdout + run.stderr)
    check(f"{name} heap audit 0 live",
          "0 live blocks, 0 live bytes" in run.stderr,
          run.stderr)
    got = run.stdout.splitlines()
    check(f"{name} trace exact ({len(expected_lines)} lines)",
          got == expected_lines,
          next((f"line {i}: got {g!r} want {w!r}"
                for i, (g, w) in enumerate(
                    zip(got, expected_lines)) if g != w),
               f"length got {len(got)} "
               f"want {len(expected_lines)}"))


def flat_literal(ops):
    flat = [str(v) for op in ops for v in op]
    return "[" + ",".join(flat) + "]"


def bstr(v):
    return "true" if v else "false"


# ---------------------------------------------------------------- set
class DenseSet:
    """Python set + HashMap dense-order mirroring:
    insertion order, removal swaps last into hole."""

    def __init__(self):
        self.order = []
        self.members = set()

    def insert(self, x):
        if x in self.members:
            return False
        self.members.add(x)
        self.order.append(x)
        return True

    def discard(self, x):
        if x not in self.members:
            return False
        self.members.discard(x)
        i = self.order.index(x)
        self.order[i] = self.order[-1]
        self.order.pop()
        return True

    def pop(self):
        if not self.order:
            return None
        x = self.order[-1]
        self.discard(x)
        return x


def set_program(ops):
    return r'''
import "std/set.nx";
function print_sorted(name:string,v:Vector<long long>):void {
    v.sort();
    print(name,v.length());
    for i in range(0,v.length()) {print(v.at(i));}
}
let a=Set<long long>();
let b=Set<long long>();
let ops:Vector<long long>=''' + flat_literal(ops) + r''';
let i:long long=0;
while i<ops.length() {
    let op=ops.at(i); let x=ops.at(i+1); i=i+2;
    if op==0 {print("ins_a",a.insert(x));}
    if op==1 {print("ins_b",b.insert(x));}
    if op==2 {print("dis_a",a.discard(x));}
    if op==3 {print("dis_b",b.discard(x));}
    if op==4 {let u=a.union(b.clone());
        print_sorted("union",u.to_vector());}
    if op==5 {let u=a.intersection(b.clone());
        print_sorted("inter",u.to_vector());}
    if op==6 {let u=a.difference(b.clone());
        print_sorted("diff",u.to_vector());}
    if op==7 {let u=a.symmetric_difference(b.clone());
        print_sorted("sym",u.to_vector());}
    if op==8 {print("subset",a.is_subset(b.clone()));}
    if op==9 {print("superset",a.is_superset(b.clone()));}
    if op==10 {print("disjoint",a.is_disjoint(b.clone()));}
    if op==11 {print("equals",a.equals(b.clone()));}
    if op==12 {a.update(b.clone());
        print("len_a",a.length());}
    if op==13 {a.intersection_update(b.clone());
        print("len_a",a.length());}
    if op==14 {a.difference_update(b.clone());
        print("len_a",a.length());}
    if op==15 {a.symmetric_difference_update(b.clone());
        print("len_a",a.length());}
    if op==16 {a.clear();print("len_a",a.length());}
    if op==17 {let p=a.pop();
        if p.is_none() {print("pop_a",-999);}
        else {print("pop_a",p.unwrap());}}
    if op==18 {print("has_a",a.contains(x));}
    if op==19 {print("dense_a",a.length());
        for j in range(0,a.length()) {print(a.at(j));}}
    if op==20 {print("proper_sub",
        a.is_proper_subset(b.clone()));}
    if op==21 {b.clear();print("len_b",b.length());}
}
print("final",a.length(),b.length());
'''


def set_expected(ops):
    a, b = DenseSet(), DenseSet()
    out = []

    def sorted_lines(name, members):
        out.append(f"{name} {len(members)}")
        out.extend(str(v) for v in sorted(members))

    for op, x in ops:
        if op == 0:
            out.append(f"ins_a {bstr(a.insert(x))}")
        elif op == 1:
            out.append(f"ins_b {bstr(b.insert(x))}")
        elif op == 2:
            out.append(f"dis_a {bstr(a.discard(x))}")
        elif op == 3:
            out.append(f"dis_b {bstr(b.discard(x))}")
        elif op == 4:
            sorted_lines("union", a.members | b.members)
        elif op == 5:
            sorted_lines("inter", a.members & b.members)
        elif op == 6:
            sorted_lines("diff", a.members - b.members)
        elif op == 7:
            sorted_lines("sym", a.members ^ b.members)
        elif op == 8:
            out.append(f"subset {bstr(a.members <= b.members)}")
        elif op == 9:
            out.append(f"superset {bstr(a.members >= b.members)}")
        elif op == 10:
            out.append(
                f"disjoint {bstr(a.members.isdisjoint(b.members))}")
        elif op == 11:
            out.append(f"equals {bstr(a.members == b.members)}")
        elif op == 12:
            for v in list(b.order):
                a.insert(v)
            out.append(f"len_a {len(a.order)}")
        elif op == 13:
            # Mirror intersection_update: scan dense
            # order, discard swaps last into the hole,
            # index stays on the swapped element.
            i = 0
            while i < len(a.order):
                if a.order[i] in b.members:
                    i += 1
                else:
                    a.discard(a.order[i])
            out.append(f"len_a {len(a.order)}")
        elif op == 14:
            for v in list(b.order):
                a.discard(v)
            out.append(f"len_a {len(a.order)}")
        elif op == 15:
            for v in list(b.order):
                if not a.discard(v):
                    a.insert(v)
            out.append(f"len_a {len(a.order)}")
        elif op == 16:
            a = DenseSet()
            out.append("len_a 0")
        elif op == 17:
            v = a.pop()
            out.append(f"pop_a {-999 if v is None else v}")
        elif op == 18:
            out.append(f"has_a {bstr(x in a.members)}")
        elif op == 19:
            out.append(f"dense_a {len(a.order)}")
            out.extend(str(v) for v in a.order)
        elif op == 20:
            out.append(
                f"proper_sub {bstr(a.members < b.members)}")
        elif op == 21:
            b = DenseSet()
            out.append("len_b 0")
    out.append(f"final {len(a.order)} {len(b.order)}")
    return out


# ---------------------------------------------------------------- heap
def heap_program(ops):
    return r'''
import "std/heap.nx";
let mx=BinaryHeap<long long>();
let mn=MinHeap<long long>();
let pq=PriorityHeap<long long>();
let ops:Vector<long long>=''' + flat_literal(ops) + r''';
let i:long long=0;
while i<ops.length() {
    let op=ops.at(i); let x=ops.at(i+1); let y=ops.at(i+2);
    i=i+3;
    if op==0 {mx.push(x);print("len_mx",mx.length());}
    if op==1 {let p=mx.pop();
        if p.is_none() {print("pop_mx",-999);}
        else {print("pop_mx",p.unwrap());}}
    if op==2 {let p=mx.peek();
        if p.is_none() {print("peek_mx",-999);}
        else {print("peek_mx",p.unwrap());}}
    if op==3 {mn.push(x);print("len_mn",mn.length());}
    if op==4 {let p=mn.pop();
        if p.is_none() {print("pop_mn",-999);}
        else {print("pop_mn",p.unwrap());}}
    if op==5 {let p=mn.peek();
        if p.is_none() {print("peek_mn",-999);}
        else {print("peek_mn",p.unwrap());}}
    if op==6 {pq.push(x,y);print("len_pq",pq.length());}
    if op==7 {let p=pq.pop_entry();
        if p.is_none() {print("pop_pq",-999,-999);}
        else {let e=p.take();
            print("pop_pq",e.priority,e.take_value());}}
    if op==8 {let p=pq.peek_priority();
        if p.is_none() {print("peek_pq",-999);}
        else {print("peek_pq",p.unwrap());}}
    if op==9 {let p=mx.replace_top(x);
        if p.is_none() {print("repl_mx",-999);}
        else {print("repl_mx",p.unwrap());}}
    if op==10 {print("pushpop_mn",mn.push_pop(x));}
    if op==11 {print("valid",mx.is_valid(),mn.is_valid(),
        pq.is_valid());}
    if op==12 {print("pushpop_mx",mx.push_pop(x));}
    if op==13 {let p=mn.replace_top(x);
        if p.is_none() {print("repl_mn",-999);}
        else {print("repl_mn",p.unwrap());}}
}
let dmx=mx.drain();print("drain_mx",dmx.length());
for j in range(0,dmx.length()) {print(dmx.at(j));}
let dmn=mn.drain();print("drain_mn",dmn.length());
for j in range(0,dmn.length()) {print(dmn.at(j));}
let dpq=pq.drain();print("drain_pq",dpq.length());
for j in range(0,dpq.length()) {print(dpq.at(j));}
print("empty",mx.is_empty(),mn.is_empty(),pq.is_empty());
'''


def heap_expected(ops):
    mx, mn, pq = [], [], []  # mx stored negated
    seq = 0
    out = []
    for op, x, y in ops:
        if op == 0:
            heapq.heappush(mx, -x)
            out.append(f"len_mx {len(mx)}")
        elif op == 1:
            out.append(f"pop_mx {-heapq.heappop(mx) if mx else -999}")
        elif op == 2:
            out.append(f"peek_mx {-mx[0] if mx else -999}")
        elif op == 3:
            heapq.heappush(mn, x)
            out.append(f"len_mn {len(mn)}")
        elif op == 4:
            out.append(f"pop_mn {heapq.heappop(mn) if mn else -999}")
        elif op == 5:
            out.append(f"peek_mn {mn[0] if mn else -999}")
        elif op == 6:
            heapq.heappush(pq, (x, seq, y))
            seq += 1
            out.append(f"len_pq {len(pq)}")
        elif op == 7:
            if pq:
                prio, _s, val = heapq.heappop(pq)
                out.append(f"pop_pq {prio} {val}")
            else:
                out.append("pop_pq -999 -999")
        elif op == 8:
            out.append(f"peek_pq {pq[0][0] if pq else -999}")
        elif op == 9:
            if mx:
                old = -heapq.heapreplace(mx, -x)
                out.append(f"repl_mx {old}")
            else:
                heapq.heappush(mx, -x)
                out.append("repl_mx -999")
        elif op == 10:
            out.append(f"pushpop_mn {heapq.heappushpop(mn, x)}")
        elif op == 11:
            out.append("valid true true true")
        elif op == 12:
            # Max-heap push_pop: returns max(x, top).
            if mx and x >= -mx[0]:
                out.append(f"pushpop_mx {x}")
            elif mx:
                out.append(f"pushpop_mx {-heapq.heapreplace(mx, -x)}")
            else:
                out.append(f"pushpop_mx {x}")
        elif op == 13:
            if mn:
                out.append(f"repl_mn {heapq.heapreplace(mn, x)}")
            else:
                heapq.heappush(mn, x)
                out.append("repl_mn -999")
    drain_mx = sorted((-v for v in mx), reverse=True)
    out.append(f"drain_mx {len(drain_mx)}")
    out.extend(str(v) for v in drain_mx)
    drain_mn = sorted(mn)
    out.append(f"drain_mn {len(drain_mn)}")
    out.extend(str(v) for v in drain_mn)
    drain_pq = [v for _p, _s, v in sorted(pq)]
    out.append(f"drain_pq {len(drain_pq)}")
    out.extend(str(v) for v in drain_pq)
    out.append("empty true true true")
    return out


# ---------------------------------------------------------------- bitset
def bitset_program(ops):
    return r'''
import "std/bitset.nx";
function print_bits(name:string,s:BitSet):void {
    let idx=s.set_bits();
    print(name,s.length(),s.count(),idx.length());
    for i in range(0,idx.length()) {print(idx.at(i));}
}
let a=BitSet();
let b=BitSet();
let ops:Vector<long long>=''' + flat_literal(ops) + r''';
let i:long long=0;
while i<ops.length() {
    let op=ops.at(i); let x=ops.at(i+1); let y=ops.at(i+2);
    i=i+3;
    if op==0 {let r=a.set(x);print("set_a",r.unwrap(),a.length());}
    if op==1 {let r=b.set(x);print("set_b",r.unwrap(),b.length());}
    if op==2 {let r=a.clear_bit(x);print("clr_a",r.unwrap());}
    if op==3 {let r=a.flip(x);print("flip_a",r.unwrap(),a.length());}
    if op==4 {let r=a.test(x);print("test_a",r.unwrap());}
    if op==5 {let r=a.set_range(x,y);
        print("setr_a",r.unwrap(),a.length(),a.count());}
    if op==6 {let r=a.clear_range(x,y);
        print("clrr_a",r.unwrap(),a.count());}
    if op==7 {let r=a.flip_range(x,y);
        print("flipr_a",r.unwrap(),a.length(),a.count());}
    if op==8 {let r=a.count_range(x,y);
        print("cntr_a",r.unwrap());}
    if op==9 {let r=a.shift_left(x);let s=r.take();
        a.clear();a.union_with(move s);
        print("shl_a",a.length(),a.count());}
    if op==10 {let r=a.shift_right(x);let s=r.take();
        a.clear();a.union_with(move s);
        print("shr_a",a.length(),a.count());}
    if op==11 {let u=a.union(b.clone());print_bits("union",move u);}
    if op==12 {let u=a.intersection(b.clone());
        print_bits("inter",move u);}
    if op==13 {let u=a.difference(b.clone());
        print_bits("diff",move u);}
    if op==14 {let u=a.symmetric_difference(b.clone());
        print_bits("sym",move u);}
    if op==15 {print("subset",a.is_subset(b.clone()));}
    if op==16 {print("disjoint",a.is_disjoint(b.clone()));}
    if op==17 {print("equals",a.equals(b.clone()));}
    if op==18 {let r=a.resize(x);
        print("resize_a",r.unwrap(),a.count());}
    if op==19 {let c=a.complement();a.clear();
        a.union_with(move c);
        print("comp_a",a.length(),a.count());}
    if op==20 {a.clear_all();print("clearall_a",a.length(),a.count());}
    if op==21 {let f=a.first_set();let l=a.last_set();
        let fa:long long=-1;let la:long long=-1;
        if f.is_some() {fa=f.unwrap();}
        if l.is_some() {la=l.unwrap();}
        print("firstlast_a",fa,la);}
    if op==22 {let n=a.next_set(x);
        if n.is_none() {print("next_a",-1);}
        else {print("next_a",n.unwrap());}}
    if op==23 {print_bits("bits_a",a.clone());}
    if op==24 {a.union_with(b.clone());
        print("unionwith_a",a.length(),a.count());}
    if op==25 {a.intersection_with(b.clone());
        print("interwith_a",a.length(),a.count());}
    if op==26 {let r=b.flip_range(x,y);
        print("flipr_b",r.unwrap(),b.length(),b.count());}
    if op==27 {b.clear();print("clear_b",b.length());}
}
print("final",a.length(),a.count(),b.length(),b.count());
'''


class BitModel:
    def __init__(self):
        self.bits = 0
        self.length = 0

    def set(self, i):
        prev = bool(self.bits >> i & 1) if i < self.length else False
        self.bits |= 1 << i
        self.length = max(self.length, i + 1)
        return prev

    def clear_bit(self, i):
        if i >= self.length:
            return False
        prev = bool(self.bits >> i & 1)
        self.bits &= ~(1 << i)
        return prev

    def flip(self, i):
        self.bits ^= 1 << i
        self.length = max(self.length, i + 1)
        return bool(self.bits >> i & 1)

    def mask(self):
        if self.length == 0:
            self.bits = 0
        else:
            self.bits &= (1 << self.length) - 1

    def count(self):
        return bin(self.bits).count("1")

    def indices(self):
        return [i for i in range(self.length)
                if self.bits >> i & 1]


def bitset_expected(ops):
    a, b = BitModel(), BitModel()
    out = []

    def bits_lines(name, m):
        idx = m.indices()
        out.append(f"{name} {m.length} {m.count()} {len(idx)}")
        out.extend(str(v) for v in idx)

    def range_mask(lo, hi):
        return ((1 << hi) - 1) ^ ((1 << lo) - 1) if hi > lo else 0

    for op, x, y in ops:
        if op == 0:
            out.append(f"set_a {bstr(a.set(x))} {a.length}")
        elif op == 1:
            out.append(f"set_b {bstr(b.set(x))} {b.length}")
        elif op == 2:
            out.append(f"clr_a {bstr(a.clear_bit(x))}")
        elif op == 3:
            out.append(f"flip_a {bstr(a.flip(x))} {a.length}")
        elif op == 4:
            v = bool(a.bits >> x & 1) if x < a.length else False
            out.append(f"test_a {bstr(v)}")
        elif op == 5:
            a.bits |= range_mask(x, y)
            a.length = max(a.length, y)
            out.append(f"setr_a {y - x} {a.length} {a.count()}")
        elif op == 6:
            a.bits &= ~range_mask(x, y)
            a.mask()
            out.append(f"clrr_a {y - x} {a.count()}")
        elif op == 7:
            a.bits ^= range_mask(x, y)
            a.length = max(a.length, y)
            a.mask()
            out.append(f"flipr_a {y - x} {a.length} {a.count()}")
        elif op == 8:
            end = min(y, a.length)
            c = bin(a.bits & range_mask(x, end)).count("1") \
                if end > x else 0
            out.append(f"cntr_a {c}")
        elif op == 9:
            a.bits <<= x
            a.length += x
            out.append(f"shl_a {a.length} {a.count()}")
        elif op == 10:
            a.bits >>= x
            a.length = max(0, a.length - x)
            a.mask()
            out.append(f"shr_a {a.length} {a.count()}")
        elif op == 11:
            m = BitModel()
            m.bits = a.bits | b.bits
            m.length = max(a.length, b.length)
            bits_lines("union", m)
        elif op == 12:
            m = BitModel()
            m.bits = a.bits & b.bits
            m.length = min(a.length, b.length)
            m.mask()
            bits_lines("inter", m)
        elif op == 13:
            m = BitModel()
            m.bits = a.bits & ~b.bits
            m.length = a.length
            m.mask()
            bits_lines("diff", m)
        elif op == 14:
            m = BitModel()
            m.bits = a.bits ^ b.bits
            m.length = max(a.length, b.length)
            m.mask()
            bits_lines("sym", m)
        elif op == 15:
            out.append(f"subset {bstr(a.bits & ~b.bits == 0)}")
        elif op == 16:
            out.append(f"disjoint {bstr(a.bits & b.bits == 0)}")
        elif op == 17:
            out.append(f"equals {bstr(a.bits == b.bits)}")
        elif op == 18:
            a.length = x
            a.mask()
            out.append(f"resize_a {a.length} {a.count()}")
        elif op == 19:
            if a.length:
                a.bits = (~a.bits) & ((1 << a.length) - 1)
            out.append(f"comp_a {a.length} {a.count()}")
        elif op == 20:
            a.bits = 0
            out.append(f"clearall_a {a.length} {a.count()}")
        elif op == 21:
            idx = a.indices()
            out.append(f"firstlast_a {idx[0] if idx else -1} "
                       f"{idx[-1] if idx else -1}")
        elif op == 22:
            nxt = [i for i in a.indices() if i >= max(x, 0)]
            out.append(f"next_a {nxt[0] if nxt else -1}")
        elif op == 23:
            bits_lines("bits_a", a)
        elif op == 24:
            a.bits |= b.bits
            a.length = max(a.length, b.length)
            out.append(f"unionwith_a {a.length} {a.count()}")
        elif op == 25:
            a.bits &= b.bits
            a.length = min(a.length, b.length)
            a.mask()
            out.append(f"interwith_a {a.length} {a.count()}")
        elif op == 26:
            b.bits ^= range_mask(x, y)
            b.length = max(b.length, y)
            b.mask()
            out.append(f"flipr_b {y - x} {b.length} {b.count()}")
        elif op == 27:
            b = BitModel()
            out.append("clear_b 0")
    out.append(f"final {a.length} {a.count()} "
               f"{b.length} {b.count()}")
    return out


# ---------------------------------------------------------------- edges
EDGE_PROGRAM = r'''
import "std/set.nx";
import "std/heap.nx";
import "std/bitset.nx";
// Set edges: empty algebra, errors, strings, map keys.
let e=Set<long long>();
let u=e.union(e.clone());print("empty_union",u.length());
let bad=e.remove(7);print("remove_absent",bad.is_err(),bad.unwrap_err());
let tp=e.try_pop();print("try_pop_empty",tp.is_err(),tp.unwrap_err());
let words=Set<string>();words.insert("pear");words.insert("apple");
words.insert("pear");print("words",words.length(),words.contains("fig"));
let wv=words.to_vector();wv.sort();
print("words_sorted",wv.at(0),wv.at(1));
let m=HashMap<string,long long>();m.put("x",1);m.put("y",2);
let keys=set_from_map_keys<string,long long>(move m);
print("map_keys",keys.length(),keys.contains("x"));
let dup=Vector<long long>();dup.push(4);dup.push(4);dup.push(5);
let ds=set_from_vector<long long>(move dup);print("from_vector",ds.length());
let clone=ds.clone();clone.insert(9);
print("clone_indep",ds.length(),clone.length());
// Heap edges: capacity error, empty replace/push_pop,
// merge, sorted snapshot, Reverse min via BinaryHeap.
let cap=BinaryHeap<long long>.with_capacity(-1);
print("cap_err",cap.is_err(),cap.unwrap_err());
let h=BinaryHeap<long long>();
let r0=h.replace_top(5);print("repl_empty",r0.is_none(),h.length());
print("pushpop_one",h.push_pop(3));
let h2=BinaryHeap<long long>();h2.push(10);h2.push(1);
h.merge(move h2);print("merged",h.length(),h.is_valid());
let sorted=h.to_sorted_vector();
print("sorted",sorted.at(0),sorted.at(1),sorted.at(2),h.length());
let rev=BinaryHeap<Reverse<long long>>();
rev.push(Reverse<long long>(8));rev.push(Reverse<long long>(2));
let rp=rev.pop();let rv=rp.take();print("reverse_min",rv.value);
let fe=PriorityHeap<long long>.from_entries(
    Vector<long long>(),Vector<long long>());
print("from_entries_empty",fe.is_ok());
// PriorityHeap move-only values, merge ties, max queue.
let pq=PriorityHeap<Vector<long long>>();
let v1=Vector<long long>();v1.push(11);pq.push(1,move v1);
let other=PriorityHeap<Vector<long long>>();
let v2=Vector<long long>();v2.push(22);other.push(1,move v2);
let v3=Vector<long long>();v3.push(33);other.push(0,move v3);
pq.merge(move other);
let drained=pq.drain();
print("pq_merge_drain",drained.length());
let d0=drained.remove(0);print("pq_first",d0.at(0));
let d1=drained.remove(0);print("pq_second",d1.at(0));
let mx=MaxPriorityHeap<string>();
mx.push(1,"low");mx.push(9,"high");mx.push(9,"later");
let e1=mx.pop_entry();let ev1=e1.take();
print("maxpq",ev1.priority,ev1.take_value());
let e2=mx.pop_entry();let ev2=e2.take();
print("maxpq_fifo",ev2.priority,ev2.take_value());
mx.clear();print("maxpq_clear",mx.is_empty());
// BitSet edges: errors, cap, from_words masking,
// filled, resize truncation, trailing-length equality.
let wl=BitSet.with_length(-1);
print("with_length_err",wl.is_err(),wl.unwrap_err());
let filled_r=BitSet.filled(70,true);
let filled=filled_r.take();
print("filled",filled.length(),filled.count(),filled.all());
let words_in=Vector<unsigned long long>();
words_in.push(18446744073709551615);
let fw=BitSet.from_words(move words_in,4);
let fwb=fw.take();
print("from_words_masked",fwb.length(),fwb.count());
let words_bad=Vector<unsigned long long>();words_bad.push(1);
let fwb2=BitSet.from_words(move words_bad,65);
print("from_words_err",fwb2.is_err());
let idx=Vector<long long>();idx.push(3);idx.push(-1);
let fi=BitSet.from_indices(move idx);
print("from_indices_err",fi.is_err());
let bs=BitSet();
let cap_err=bs.set(bitset_max_bits());
print("cap_set_err",cap_err.is_err(),bs.length());
let grow_err=bs.grow(bitset_max_bits()+1);
print("cap_grow_err",grow_err.is_err());
let _s=bs.set(10);let _s2=bs.set(3);
let rs=bs.resize(4);
print("resize_trunc",rs.unwrap(),bs.count());
let longer=BitSet();let _g=longer.grow(100);
let _s3=longer.set(3);
print("equals_trailing",bs.equals(longer.clone()),
    bs.length(),longer.length());
let sh_err=bs.shift_left(bitset_max_bits());
print("shift_cap_err",sh_err.is_err());
let neg=bs.test(-2);print("test_neg_err",neg.is_err());
print("none_any",bs.none_set(),bs.any());
let empty_bs=BitSet();
print("empty_all",empty_bs.all(),empty_bs.none_set());
'''

EDGE_EXPECTED = [
    "empty_union 0",
    "remove_absent true 1",
    "try_pop_empty true 1",
    "words 2 false",
    "words_sorted apple pear",
    "map_keys 2 true",
    "from_vector 2",
    "clone_indep 2 3",
    "cap_err true 2",
    "repl_empty true 1",
    "pushpop_one 5",
    "merged 3 true",
    "sorted 1 3 10 3",
    "reverse_min 2",
    "from_entries_empty true",
    "pq_merge_drain 3",
    "pq_first 33",
    "pq_second 11",
    "maxpq 9 high",
    "maxpq_fifo 9 later",
    "maxpq_clear true",
    "with_length_err true 1",
    "filled 70 70 true",
    "from_words_masked 4 4",
    "from_words_err true",
    "from_indices_err true",
    "cap_set_err true 0",
    "cap_grow_err true",
    "resize_trunc 4 1",
    "equals_trailing true 4 100",
    "shift_cap_err true",
    "test_neg_err true",
    "none_any false true",
    "empty_all true true",
]

# ---------------------------------------------------------------- bits
def bits_program(values):
    lines = ['import "std/bitset.nx";',
             "let probe=BitSet();"
             "let _p=probe.set(1);"]
    for v in values:
        lines.append(
            f"print(bits_popcount64({v}),"
            f"bits_count_trailing_zeros64({v}),"
            f"bits_count_leading_zeros64({v}),"
            f"bits_lowest_set64({v}),"
            f"bits_highest_set64({v}),"
            f"bits_rotate_left64({v},13),"
            f"bits_rotate_right64({v},-5),"
            f"bits_reverse64({v}));")
    return "\n".join(lines) + "\n"


def bits_expected(values):
    mask = (1 << 64) - 1
    out = []
    for v in values:
        ctz = 64 if v == 0 else (v & -v).bit_length() - 1
        clz = 64 if v == 0 else 64 - v.bit_length()
        lowest = -1 if v == 0 else ctz
        highest = -1 if v == 0 else v.bit_length() - 1
        rotl = ((v << 13) | (v >> 51)) & mask
        rotr = ((v >> 5) | (v << 59)) & mask  # right by -5 = left 5? no
        # bits_rotate_right64(v,-5): n=-5 mod 64=59,
        # rotate right by 59 == rotate left by 5.
        rotr = ((v << 5) | (v >> 59)) & mask
        rev = int(format(v, "064b")[::-1], 2)
        out.append(f"{bin(v).count('1')} {ctz} {clz} {lowest} "
                   f"{highest} {rotl} {rotr} {rev}")
    return out


# ---------------------------------------------------------------- property
PROP_PROGRAM = r'''
import "std/testing_property.nx";
import "std/set.nx";
import "std/heap.nx";
import "std/bitset.nx";
function show(name:string,r:PropResult):void {
    print(name,r.passed,r.cases_run,r.failure_code);
}
let set_body:PropBody=closure (d:Draw):long long {
    let av=d.vector_ints(0,20,0,15);
    let bv=d.vector_ints(0,20,0,15);
    let a=Set<long long>.from_vector(av.clone());
    let b=Set<long long>.from_vector(bv.clone());
    let u=a.union(b.clone());
    let inter=a.intersection(b.clone());
    if u.length()!=a.length()+b.length()-inter.length() {
        return 1;
    }
    if !a.is_subset(u.clone()) {return 2;}
    if !b.is_subset(u.clone()) {return 3;}
    let diff=a.difference(b.clone());
    if diff.length()+inter.length()!=a.length() {return 4;}
    if !diff.is_disjoint(inter.clone()) {return 5;}
    let sym=a.symmetric_difference(b.clone());
    if sym.length()!=u.length()-inter.length() {return 6;}
    if !a.equals(a.clone()) {return 7;}
    return 0;
};
show("set_algebra",prop_run(set_body,13,200));
let heap_body:PropBody=closure (d:Draw):long long {
    let v=d.vector_ints(0,30,-50,50);
    let sum:long long=0;
    for i in range(0,v.length()) {sum=sum+v.at(i);}
    let h=BinaryHeap<long long>.from_vector(v.clone());
    if !h.is_valid() {return 11;}
    let drained=h.drain();
    if drained.length()!=v.length() {return 12;}
    let dsum:long long=0;
    for i in range(0,drained.length()) {
        dsum=dsum+drained.at(i);
        if i>0 && drained.at(i-1)<drained.at(i) {return 13;}
    }
    if dsum!=sum {return 14;}
    let mn=MinHeap<long long>.from_vector(v.clone());
    let md=mn.drain();
    for i in range(1,md.length()) {
        if md.at(i-1)>md.at(i) {return 15;}
    }
    return 0;
};
show("heap_drain",prop_run(heap_body,17,200));
let bit_body:PropBody=closure (d:Draw):long long {
    let idx=d.vector_ints(0,24,0,140);
    let made=BitSet.from_indices(idx.clone());
    if made.is_err() {return 21;}
    let bs=made.take();
    let distinct=Set<long long>.from_vector(idx.clone());
    if bs.count()!=distinct.length() {return 22;}
    let k=d.int_range(0,70);
    let shifted_r=bs.shift_left(k);
    if shifted_r.is_err() {return 23;}
    let shifted=shifted_r.take();
    if shifted.count()!=bs.count() {return 24;}
    let back_r=shifted.shift_right(k);
    if back_r.is_err() {return 25;}
    let back=back_r.take();
    if !back.equals(bs.clone()) {return 26;}
    let comp=bs.complement();
    if comp.count()!=bs.length()-bs.count() {return 27;}
    let idxs=bs.set_bits();
    if idxs.length()!=bs.count() {return 28;}
    for i in range(1,idxs.length()) {
        if idxs.at(i-1)>=idxs.at(i) {return 29;}
    }
    return 0;
};
show("bitset_laws",prop_run(bit_body,19,200));
let pq_body:PropBody=closure (d:Draw):long long {
    let prios=d.vector_ints(0,24,0,5);
    let pq=PriorityHeap<long long>();
    for i in range(0,prios.length()) {
        pq.push(prios.at(i),i);
    }
    if !pq.is_valid() {return 31;}
    let last_prio:long long=-1;
    let last_index:long long=-1;
    while !pq.is_empty() {
        let entry_r=pq.try_pop_entry();
        if entry_r.is_err() {return 32;}
        let entry=entry_r.take();
        let index=entry.take_value();
        if entry.priority<last_prio {return 33;}
        if entry.priority==last_prio &&
                index<last_index {return 34;}
        last_prio=entry.priority;
        last_index=index;
    }
    return 0;
};
show("priority_fifo",prop_run(pq_body,23,200));
'''

PROP_EXPECTED = [
    "set_algebra true 200 0",
    "heap_drain true 200 0",
    "bitset_laws true 200 0",
    "priority_fifo true 200 0",
]

SCALE_PROGRAM = r'''
import "std/set.nx";
import "std/heap.nx";
import "std/bitset.nx";
import "std/bit.nx";
import "std/nx/heapq.nx";
let s=Set<long long>();
for i in range(0,100000) {s.insert(i);}
let t=Set<long long>();
for i in range(50000,150000) {t.insert(i);}
let u=s.union(move t);
print("set_scale",s.length(),u.length(),u.contains(149999));
let h=BinaryHeap<long long>();
let sum:long long=0;
for i in range(0,50000) {
    let v=(i*2654435761)%1000003;
    h.push(v);sum=sum+v;
}
print("heap_scale_valid",h.is_valid(),h.length());
let drained=h.drain();
let dsum:long long=0;let ordered=true;
for i in range(0,drained.length()) {
    dsum=dsum+drained.at(i);
    if i>0 && drained.at(i-1)<drained.at(i) {ordered=false;}
}
print("heap_scale_drain",drained.length(),ordered,dsum==sum,
    drained.at(0)>=drained.at(49999));
let pq=PriorityHeap<long long>();
for i in range(0,20000) {pq.push(i%97,i);}
let last:long long=-1;let pq_ordered=true;let pq_count:long long=0;
while !pq.is_empty() {
    let e_r=pq.try_pop_entry();let e=e_r.take();
    if e.priority<last {pq_ordered=false;}
    last=e.priority;pq_count=pq_count+1;
    let _v=e.take_value();
}
print("pq_scale",pq_count,pq_ordered);
let bs=BitSet();
let _r1=bs.set_range(0,1000000);
let _r2=bs.flip_range(500000,1500000);
let sb=bs.set_bits();
print("bitset_scale",bs.length(),bs.count(),sb.length());
let cr=bs.count_range(0,500000);
print("bitset_scale_range",cr.unwrap());
print("coimport_bit",popcount32(255));
'''
SCALE_EXPECTED = [
    "set_scale 100000 150000 true",
    "heap_scale_valid true 50000",
    "heap_scale_drain 50000 true true true",
    "pq_scale 20000 true",
    "bitset_scale 1500000 1000000 1000000",
    "bitset_scale_range 500000",
    "coimport_bit 8",
]

REJECTS = [
    ("must_use_bitset_set",
     'import "std/bitset.nx";\nlet b=BitSet();\nb.set(1);\n'),
    ("must_use_set_remove",
     'import "std/set.nx";\nlet s=Set<long long>();\ns.remove(1);\n'),
    ("must_use_heap_try_pop",
     'import "std/heap.nx";\nlet h=BinaryHeap<long long>();\n'
     'h.try_pop();\n'),
    ("move_only_binary_heap",
     'import "std/heap.nx";\n'
     'let h=BinaryHeap<Vector<long long>>();\nprint(h.length());\n'),
    ("set_double_key",
     'import "std/set.nx";\nlet s=Set<double>();\nprint(s.length());\n'),
    ("set_bool_key",
     'import "std/set.nx";\nlet s=Set<bool>();\nprint(s.length());\n'),
]


def main():
    rng = random.Random(13013)
    set_ops = []
    for _ in range(600):
        op = rng.choice([0, 0, 0, 1, 1, 1, 2, 3, 4, 5, 6, 7,
                         8, 9, 10, 11, 12, 13, 14, 15, 17,
                         18, 19, 20])
        set_ops.append((op, rng.randint(-5, 30)))
    set_ops += [(16, 0), (21, 0), (17, 0), (4, 0), (19, 0)]
    heap_ops = []
    for _ in range(600):
        op = rng.choice([0, 0, 1, 2, 3, 3, 4, 5, 6, 6, 7, 8,
                         9, 10, 11, 12, 13])
        heap_ops.append((op, rng.randint(-20, 60),
                         rng.randint(0, 999)))
    bit_ops = []
    for _ in range(500):
        op = rng.choice([0, 0, 1, 1, 2, 3, 4, 5, 6, 7, 8,
                         11, 12, 13, 14, 15, 16, 17, 21, 22,
                         23, 24, 25, 26])
        x = rng.randint(0, 200)
        y = x + rng.randint(0, 90)
        bit_ops.append((op, x, y))
    # Scripted shift/resize/complement segment (kept
    # small so lengths stay bounded), then more random.
    bit_ops += [(9, 65, 0), (10, 65, 0), (9, 1, 0), (10, 130, 0),
                (18, 70, 0), (19, 0, 0), (20, 0, 0), (23, 0, 0),
                (27, 0, 0), (11, 0, 0)]
    for _ in range(200):
        op = rng.choice([0, 1, 3, 5, 7, 11, 14, 23])
        x = rng.randint(0, 200)
        bit_ops.append((op, x, x + rng.randint(0, 90)))
    bit_values = [0, 1, 2, 3, 8, 255, 1 << 63, (1 << 64) - 1,
                  0x0123456789ABCDEF, 0x8000000000000001,
                  rng.getrandbits(64), rng.getrandbits(64)]

    with tempfile.TemporaryDirectory() as td:
        tmp = Path(td)
        shutil.copytree(ROOT / "std", tmp / "std",
                        ignore=shutil.ignore_patterns("*.o"))
        run_program(tmp, "set_diff", set_program(set_ops),
                    set_expected(set_ops))
        run_program(tmp, "heap_diff", heap_program(heap_ops),
                    heap_expected(heap_ops))
        run_program(tmp, "bitset_diff", bitset_program(bit_ops),
                    bitset_expected(bit_ops))
        run_program(tmp, "edges", EDGE_PROGRAM, EDGE_EXPECTED)
        run_program(tmp, "bits_helpers", bits_program(bit_values),
                    bits_expected(bit_values))
        run_program(tmp, "property", PROP_PROGRAM, PROP_EXPECTED)
        run_program(tmp, "scale", SCALE_PROGRAM, SCALE_EXPECTED)
        for name, code in REJECTS:
            src = tmp / f"{name}.nx"
            src.write_text(code)
            p = subprocess.run(
                [str(ROOT / "nxc-self"), "check", str(src)],
                capture_output=True, text=True, timeout=120,
                cwd=tmp)
            check(f"reject {name}", p.returncode != 0,
                  p.stdout + p.stderr)
    print(f"item13a: {checks} checks, {len(failures)} failures; "
          f"set_ops={len(set_ops)} heap_ops={len(heap_ops)} "
          f"bit_ops={len(bit_ops)} property_cases=800")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
