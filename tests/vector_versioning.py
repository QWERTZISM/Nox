#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Vector inline accessors, loop versioning, speculative reduction (0.122).

length/capacity/is_empty load the descriptor directly; at/set inline when
proven/adaptive/record/resource (guard kept when unproven); push/append
take a fast path and call the method to grow/promote. Small while loops
are versioned: (A) ind<boundVar with cont.at/set(ind) under a runtime
bound<=length guard, (B) chunked push loops whose room is proven per
chunk with a slow single iteration on grow/promote; adaptive-width
push loops with an affine/constant item are width-versioned per chunk
(narrow copy only when every chunk item fits, clamped at the fit
boundary), and the proven induction step add is emitted unchecked in
fast copies (huge steps take the exact slow copy). Checked-add
reduction loops run speculative 1024-element chunks validated by a
term-magnitude flag, redoing the chunk with the exact checked chain
when validation fails. Panics stay exit 101 with the original site.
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

V = 'import "std/vector.nx";\n'

with tempfile.TemporaryDirectory() as td:
    tmp = Path(td)
    shutil.copytree(ROOT / "std", tmp / "std",
                    ignore=shutil.ignore_patterns("*.o"))
    # Inline accessors + push fast/slow paths.
    expect(tmp, "push-growth", V + """
let v = Vector<long long>();
let i: long long = 0;
while i < 10000 { v.push(i * 3); i = i + 1; }
print(v.length()); print(v.capacity() >= 10000); print(v.is_empty());
print(v.at(0)); print(v.at(9999));
""", "10000\ntrue\nfalse\n0\n29997\n")
    expect(tmp, "push-promote", V + """
let v = Vector<long long>();
v.push(1); v.append(5000000000); v.push(2);
print(v.at(0)); print(v.at(1)); print(v.at(2)); print(v.length());
""", "1\n5000000000\n2\n3\n")
    expect(tmp, "push-record", V + """
struct P { x: long long; y: long long; }
let v = Vector<P>();
let i: long long = 0;
while i < 5000 { v.push(P(i, i + 1)); i = i + 1; }
let p = v.at(4999);
print(p.x); print(p.y); print(v.length());
""", "4999\n5000\n5000\n")
    expect(tmp, "set-at-unproven", V + """
let v = Vector<unsigned char>();
v.push((unsigned char)7); v.push((unsigned char)9);
let i: long long = 1;
v.set(i, (unsigned char)42);
print(v.at(i));
""", "42\n")
    expect_panic(tmp, "at-oob-panic", V + """
let v = Vector<long long>();
v.push(1);
let i: long long = 5;
print(v.at(i));
""")
    expect_panic(tmp, "set-oob-panic", V + """
struct P { x: long long; }
let v = Vector<P>();
v.push(P(1));
let i: long long = -1;
v.set(i, P(2));
""")
    expect(tmp, "push-move-only", V + """
class Box { public let n: long long;
    public constructor(x: long long) { self.n = x; }
    destructor() { } }
let v = Vector<Box>();
let i: long long = 0;
while i < 100 { v.push(Box(i)); i = i + 1; }
print(v.length());
""", "100\n")
    expect_reject(tmp, "const-push-reject", V + """
const v = Vector<long long>();
v.push(1);
""", "mutable")
    # Versioning A: bound variable, step variable, guard fallback.
    expect(tmp, "version-a-sieve", V + """
let n: long long = 1000;
let v = Vector<unsigned char>();
v.reserve(n);
let i: long long = 0;
while i < n { v.push((unsigned char)0); i = i + 1; }
let count: long long = 0;
i = 2;
while i < n {
    if v.at(i) == (unsigned char)0 {
        count = count + 1;
        if i * i < n {
            let j: long long = i * i;
            while j < n { v.set(j, (unsigned char)1); j = j + i; }
        }
    }
    i = i + 1;
}
print(count);
""", "168\n")
    expect_panic(tmp, "version-a-bound-over-len", V + """
let v = Vector<long long>();
v.push(1); v.push(2);
let n: long long = 10;
let i: long long = 0;
let s: long long = 0;
while i < n { s = s + v.at(i); i = i + 1; }
print(s);
""")
    expect(tmp, "version-a-negative-step", V + """
let v = Vector<long long>();
let i: long long = 0;
while i < 10 { v.push(i); i = i + 1; }
let n: long long = 10;
let step: long long = -1;
i = 9;
let s: long long = 0;
while i < n { s = s + v.at(i); i = i + step; if i < 0 { break; } }
print(s);
""", "45\n")
    # Versioning B: chunked push, promotion mid-loop, length bound.
    expect(tmp, "version-b-promote", V + """
let v = Vector<long long>();
let i: long long = 0;
while i < 200000 { v.push(i * 30000); i = i + 1; }
print(v.length()); print(v.at(199999));
""", "200000\n5999970000\n")
    expect(tmp, "version-b-bound-var", V + """
let v = Vector<int>();
let n: long long = 5000;
let i: long long = 0;
while i < n { v.push((int)i); i = i + 1; }
print(v.length()); print(v.at(4999));
""", "5000\n4999\n")
    # Width versioning: narrow/wide chunk copies, boundary crossing.
    expect(tmp, "version-b-width-cross", V + """
let v = Vector<long long>();
let i: long long = 2147483640;
while i < 2147483660 { v.push(i); i = i + 1; }
print(v.length()); print(v.at(0)); print(v.at(7)); print(v.at(8));
print(v.at(19));
""", "20\n2147483640\n2147483647\n2147483648\n2147483659\n")
    expect(tmp, "version-b-width-below", V + """
let v = Vector<long long>();
let i: long long = -2147483655;
while i < -2147483640 { v.push(i); i = i + 1; }
print(v.length()); print(v.at(0)); print(v.at(14));
""", "15\n-2147483655\n-2147483641\n")
    expect(tmp, "version-b-width-offset", V + """
let v = Vector<long long>();
let i: long long = 2147483640;
while i < 2147483655 { v.push(i + 5); i = i + 1; }
print(v.length()); print(v.at(2)); print(v.at(3)); print(v.at(14));
""", "15\n2147483647\n2147483648\n2147483659\n")
    expect(tmp, "version-b-width-const", V + """
let v = Vector<long long>();
let i: long long = 0;
while i < 100000 { v.push(7); i = i + 1; }
v.push(5000000000);
let j: long long = 0;
while j < 1000 { v.push(-3); j = j + 1; }
print(v.length()); print(v.at(99999)); print(v.at(100000));
print(v.at(101000));
""", "101001\n7\n5000000000\n-3\n")
    expect(tmp, "version-b-width-grow", V + """
let v = Vector<long long>();
let i: long long = 0;
while i < 1000000 { v.push(i - 500000); i = i + 1; }
print(v.length()); print(v.at(0)); print(v.at(999999));
""", "1000000\n-500000\n499999\n")
    # Step-add elision: huge step keeps exact slow-copy semantics.
    expect(tmp, "version-a-huge-step", V + """
let v = Vector<unsigned char>();
let i: long long = 0;
while i < 10 { v.push((unsigned char)0); i = i + 1; }
let n: long long = 10;
let step: long long = 3000000000;
let j: long long = 0;
while j < n { v.set(j, (unsigned char)1); j = j + step; }
print(v.at(0)); print(v.at(1)); print(j);
""", "1\n0\n3000000000\n")
    expect_panic(tmp, "version-a-step-overflow", V + """
let v = Vector<unsigned char>();
let i: long long = 0;
while i < 10 { v.push((unsigned char)0); i = i + 1; }
let n: long long = 10;
let step: long long = 9223372036854775807;
let j: long long = 1;
while j < n { v.set(j, (unsigned char)1); j = j + step; }
print(j);
""")
    expect(tmp, "version-a-unroll", V + """
let v = Vector<unsigned char>();
let i: long long = 0;
while i < 100 { v.push((unsigned char)0); i = i + 1; }
let n: long long = 100;
let step: long long = 7;
let j: long long = 3;
while j < n { v.set(j, (unsigned char)1); j = j + step; }
print(j); print(v.at(3)); print(v.at(94)); print(v.at(95));
let k: long long = 0;
while k < n { v.set(k, (unsigned char)2); k = k + 30; }
print(k); print(v.at(90)); print(v.at(91));
""", "101\n1\n1\n0\n120\n2\n0\n")
    # Reduction: fast chunk, redo paths, overflow panics.
    expect(tmp, "reduction-struct", V + """
struct P { x: long long; y: long long; }
let v = Vector<P>();
let i: long long = 0;
while i < 5000 { v.push(P(i, 2 * i)); i = i + 1; }
let s: long long = 0;
i = 0;
while i < v.length() { let p = v.at(i); s = s + p.x + p.y; i = i + 1; }
print(s); print(i);
""", "37492500\n5000\n")
    expect(tmp, "reduction-negative-redo", V + """
struct P { x: long long; y: long long; }
let v = Vector<P>();
let i: long long = 0;
while i < 3000 { v.push(P(i - 1500, 7)); i = i + 1; }
let s: long long = 100;
i = 0;
while i < v.length() { let p = v.at(i); s = s + p.x + p.y; i = i + 1; }
print(s);
""", "19600\n")
    expect(tmp, "reduction-big-redo", V + """
let v = Vector<long long>();
v.push(2000000000000000); v.push(2000000000000000); v.push(-5);
let s: long long = 0;
let i: long long = 0;
while i < v.length() { s = s + v.at(i); i = i + 1; }
print(s);
""", "3999999999999995\n")
    expect(tmp, "reduction-acc-negative", V + """
let v = Vector<long long>();
let i: long long = 0;
while i < 2000 { v.push(3); i = i + 1; }
let s: long long = -5000;
i = 0;
while i < v.length() { s = s + v.at(i); i = i + 1; }
print(s);
""", "1000\n")
    expect(tmp, "reduction-start-offset", V + """
let v = Vector<long long>();
let i: long long = 0;
while i < 100 { v.push(i); i = i + 1; }
let s: long long = 0;
i = 90;
while i < v.length() { s = s + v.at(i); i = i + 1; }
print(s); print(i);
""", "945\n100\n")
    expect_panic(tmp, "reduction-overflow-fast", V + """
let v = Vector<long long>();
v.push(10); v.push(10);
let s: long long = 9223372036854775800;
let i: long long = 0;
while i < v.length() { s = s + v.at(i); i = i + 1; }
print(s);
""")
    expect_panic(tmp, "reduction-overflow-intermediate", V + """
struct P { x: long long; y: long long; }
let v = Vector<P>();
v.push(P(10, -20));
let s: long long = 9223372036854775800;
let i: long long = 0;
while i < v.length() { let p = v.at(i); s = s + p.x + p.y; i = i + 1; }
print(s);
""")
    expect_panic(tmp, "reduction-overflow-redo", V + """
let v = Vector<long long>();
v.push(-10); v.push(9223372036854775807);
let s: long long = 100;
let i: long long = 0;
while i < v.length() { s = s + v.at(i); i = i + 1; }
print(s);
""")
    expect(tmp, "reduction-empty", V + """
let v = Vector<long long>();
let s: long long = 42;
let i: long long = 0;
while i < v.length() { s = s + v.at(i); i = i + 1; }
print(s); print(i);
""", "42\n0\n")

print(f"vector_versioning: {checks - len(failures)}/{checks}")
for f in failures:
    print("FAIL", f)
raise SystemExit(1 if failures else 0)
