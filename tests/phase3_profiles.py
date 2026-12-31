#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Phase 3 library profiles depth (mission N23/N34/N38/N39/
N40 + S3.6 precedence pin + profile catalog completeness).

Executed behaviour only: view/arena shrink/reset/rewind/
mutation/owned-conversion matrix beyond tests/views_arena.py,
Unicode 15.0 Persian/ZWNJ/invalid-UTF-8/bidi record, scalar
vs SIMD with tails and NaN against a Python oracle, seeded
model-based collections (insert/delete/growth/iteration)
against a Python model with capacity-growth allocation proxy,
and the S3.6 precedence table pinned against C grouping.
Tier suites (N34), service soak (N41), NUI native (N42) and
the profile applications run as separate Phase 3 gates.
"""
import os
import random
import re
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
FRONTEND = str(ROOT / "nxc-self")
checks = 0
failures = []
skips = []


def check(name, ok, detail=""):
    global checks
    checks += 1
    print(("PASS " if ok else "FAIL ") + name +
          ("" if ok else f": {detail}"))
    if not ok:
        failures.append(name)


_counter = [0]


def build(tmp, src, opt="-O2"):
    _counter[0] += 1
    name = f"p3-{_counter[0]}"
    p = ROOT / f".{name}.nx"
    p.write_text(src)
    exe = tmp / name
    try:
        r = subprocess.run([FRONTEND, "build", str(p), opt,
                            "-o", str(exe)], capture_output=True,
                           text=True, timeout=300, cwd=ROOT)
    finally:
        p.unlink(missing_ok=True)
    return r, exe


def run_ok(tmp, name, src, expected):
    r, exe = build(tmp, src)
    if r.returncode != 0:
        check(name, False, (r.stdout + r.stderr)[:500])
        return
    q = subprocess.run([str(exe)], capture_output=True, text=True,
                       timeout=60, env={**os.environ,
                                        "NIX_BACKTRACE": "0"})
    check(name, q.returncode == 0 and q.stdout == expected,
          f"rc={q.returncode} out={q.stdout!r} want={expected!r} "
          f"err={q.stderr[:200]!r}")


def run_trap(tmp, name, src, needle):
    r, exe = build(tmp, src)
    if r.returncode != 0:
        check(name, False, "build failed: " +
              (r.stdout + r.stderr)[:400])
        return
    q = subprocess.run([str(exe)], capture_output=True, text=True,
                       timeout=60, env={**os.environ,
                                        "NIX_BACKTRACE": "0"})
    check(name, q.returncode == 101 and needle in q.stderr,
          f"rc={q.returncode} err={q.stderr[:200]!r}")


def reject(tmp, name, src):
    _counter[0] += 1
    p = ROOT / f".p3-rej-{_counter[0]}.nx"
    p.write_text(src)
    try:
        r = subprocess.run([FRONTEND, "check", str(p)],
                           capture_output=True, text=True,
                           timeout=120, cwd=ROOT)
    finally:
        p.unlink(missing_ok=True)
    check(name, r.returncode != 0,
          f"rc={r.returncode} out={(r.stdout+r.stderr)[:200]!r}")


IMP = ('import "std/vector.nx";\nimport "std/string.nx";\n'
       'import "std/arena.nx";\n')


def s36(tmp):
    # S3.6: explicit C-order table, pinned. Values cross-checked
    # against a C oracle in Phase 3 evidence.
    run_ok(tmp, "S3.6 precedence table pinned",
           "print(1<<2+1);\nprint(1|2&3);\nprint(1^3&1);\n"
           "print(1|2^3);\nprint(1<2==true);\n"
           "print(true||false&&false);\nprint(1+2<<3);\n"
           "print(8>>1+1);\nprint(1<<2<8);\nprint(2*3<<1);\n"
           "print(1&2<<1);\nprint(1<<1&3);\nprint(!true==false);\n"
           "print((1&3)==3);\n",
           "8\n3\n0\n1\ntrue\ntrue\n24\n2\ntrue\n12\n0\n2\n"
           "true\nfalse\n")
    # C grouping 1&(3==3) is rejected by type rules, as documented.
    reject(tmp, "S3.6 1&3==3 groups as C, type-rejected",
           "print(1&3==3);\n")


def n23(tmp):
    # Mutation through owner is live through the view; owned
    # conversion survives shrink/reset; regrow revalidates range.
    run_ok(tmp, "N23 view live mutation + owned survives shrink",
           IMP + """
let v=Vector<long long>();
for i in range(0,6) { v.push(i*7); }
let view=v.view(1,5);
let owned=v.clone(view);
v.set(2,999);
print(v.at(view,1));
print(owned.at(1));
let gone=v.pop(); let gone2=v.pop();
print(v.length());
print(owned.length()); print(owned.at(3));
v.push(100); v.push(200);
print(v.at(view,3));
""", "999\n14\n4\n4\n28\n100\n")
    run_trap(tmp, "N23 view traps after shrink below range",
             IMP + """
let v=Vector<long long>();
for i in range(0,4) { v.push(i); }
let view=v.view(0,4);
let gone=v.pop();
print(v.at(view,3));
""", "borrowed view")
    run_ok(tmp, "N23 arena materialize survives reset+reuse",
           IMP + """
let a=TempArena.with_capacity(32);
let m=a.checkpoint();
a.append("سلام");
let view=a.view_since(m);
let kept=a.materialize(view);
a.rewind(m);
a.append("replacement text that is longer");
print(kept.to_string());
a.reset();
print(kept.length());
print(a.length());
""", "سلام\n8\n0\n")
    run_trap(tmp, "N23 arena view traps after reset",
             IMP + """
let a=TempArena();
a.append("temp");
let view=a.view_all();
a.reset();
print(a.view_length(view));
""", "arena view")
    run_ok(tmp, "N23 string view owned conversion survives truncate",
           IMP + """
let s=String.from("hello world");
let view=s.view(6,11);
let owned=s.view_substring(view);
s.truncate(5);
print(owned.to_string());
print(s.to_string());
""", "world\nhello\n")
    run_trap(tmp, "N23 string view traps after truncate",
             IMP + """
let s=String.from("hello world");
let view=s.view(6,11);
s.truncate(5);
print(s.view_byte_at(view,0));
""", "borrowed view")


def n38(tmp):
    run_ok(tmp, "N38 Persian/ZWNJ/invalid/bidi record",
           'import "std/unicode.nx";\n'
           'import "std/unicode_bidi.nx";\n'
           'import "std/string.nx";\n' + """
let fa=String.from("سلام دنیا");
print(unicode_validate(fa.clone()));
print(fa.length());
let c=unicode_count(fa.clone()); print(c.unwrap());
let zwnj=String.from("می‌خواهم");
print(unicode_validate(zwnj.clone()));
let zc=unicode_count(zwnj.clone()); print(zc.unwrap());
let g=unicode_grapheme_count(zwnj.clone()); print(g.unwrap());
let bad=String(); bad.append_byte(0xff); bad.append_byte(0x61);
print(unicode_validate(bad.clone()));
print(unicode_first_invalid(bad.clone()));
let over=String(); over.append_byte(0xc0); over.append_byte(0xaf);
print(unicode_validate(over.clone()));
let surr=String(); surr.append_byte(0xed);
surr.append_byte(0xa0); surr.append_byte(0x80);
print(unicode_validate(surr.clone()));
let trunc=String(); trunc.append_byte(0xd8);
print(unicode_validate(trunc.clone()));
let n1=unicode_bidi_class_name(0x627); print(n1.to_string());
let n2=unicode_bidi_class_name(0x41); print(n2.to_string());
let mixed=String.from("abc سلام def");
let re=unicode_bidi_reorder(mixed.clone(),0);
let rv=re.take(); print(rv.to_string());
""",
           "true\n17\n9\ntrue\n8\n7\nfalse\n0\nfalse\nfalse\n"
           "false\nAL\nL\nabc مالس def\n")
    # Unicode data version is recorded in the module header.
    head = (ROOT / "std/unicode.nx").read_text()[:2000]
    check("N38 Unicode data version recorded (15.0/15.1)",
          "Unicode 15.0.0" in head and "15.1" in head)


def n39(tmp):
    # Scalar vs SIMD, non-multiple length 13 (tail), NaN lanes.
    run_ok(tmp, "N39 scalar vs SIMD tail + NaN",
           'import "std/simd.nx";\nimport "std/vector.nx";\n' + """
let a=Vector<double>(); let b=Vector<double>();
for i in range(0,13) { a.push((double)i+0.5); b.push(2.0); }
let scalar=0.0;
for i in range(0,13) { scalar=scalar+a.at(i)*b.at(i); }
let simd=0.0; let i:long long=0;
while i+4<=13 {
    let p=f64x2_mul(F64x2(a.at(i),a.at(i+1)),
                    F64x2(b.at(i),b.at(i+1)));
    simd=simd+p.a+p.b;
    let q=f64x2_mul(F64x2(a.at(i+2),a.at(i+3)),
                    F64x2(b.at(i+2),b.at(i+3)));
    simd=simd+q.a+q.b;
    i=i+4;
}
while i<13 { simd=simd+a.at(i)*b.at(i); i=i+1; }
print(scalar); print(simd); print(scalar==simd);
let nan=0.0/0.0;
let v=f32x4_add(F32x4(1.0,(float)nan,3.0,4.0),
                f32x4_splat(1.0));
print(v.a); print(v.b!=v.b); print(v.c); print(v.d);
let w=i32x4_add_wrapping(I32x4(2147483647,1,-5,0),
                         I32x4(1,1,5,7));
print(w.a); print(w.b); print(w.c); print(w.d);
""", "169\n169\ntrue\n2\ntrue\n4\n5\n-2147483648\n2\n0\n7\n")
    run_trap(tmp, "N39 SIMD checked lane overflow traps",
             'import "std/simd.nx";\n'
             "let w=i32x4_add_checked(I32x4(2147483647,0,0,0),"
             "I32x4(1,0,0,0));\nprint(w.a);\n",
             "panic: ")


def n40(tmp):
    # Seeded model: Vector insert/remove/push + StringMap
    # put/remove/get, digest compared to the Python model.
    rng = random.Random(20261227)
    vec = []
    smap = {}
    lines = ['import "std/vector.nx";',
             'import "std/string.nx";',
             'import "std/string_map.nx";',
             "let v=Vector<long long>();",
             "let m=StringMap<long long>();"]
    for step in range(300):
        op = rng.randrange(5)
        if op == 0 or not vec:
            val = rng.randrange(1000)
            vec.append(val)
            lines.append(f"v.push({val});")
        elif op == 1:
            idx = rng.randrange(len(vec) + 1)
            val = rng.randrange(1000)
            vec.insert(idx, val)
            lines.append(f"v.insert({idx},{val});")
        elif op == 2:
            idx = rng.randrange(len(vec))
            vec.pop(idx)
            lines.append(f"let r{step}=v.remove({idx});")
        elif op == 3:
            key = f"k{rng.randrange(40)}"
            val = rng.randrange(1000)
            smap[key] = val
            lines.append(f'm.put_text("{key}",{val});')
        else:
            key = f"k{rng.randrange(40)}"
            smap.pop(key, None)
            lines.append(f'm.remove_text("{key}");')
    digest = sum((i + 1) * x for i, x in enumerate(vec))
    lines.append("let total:long long=0;")
    lines.append("for i in range(0,v.length()) "
                 "{ total=total+(i+1)*v.at(i); }")
    lines.append("print(v.length()); print(total);")
    lines.append("print(m.length());")
    msum = sum(smap.values())
    lines.append("let mtotal:long long=0;")
    lines.append("let it=m.indices();")
    lines.append("while it.has_next() "
                 "{ mtotal=mtotal+m.value_at(it.next()); }")
    lines.append("print(mtotal);")
    src = "\n".join(lines) + "\n"
    run_ok(tmp, "N40 seeded collections model (300 ops)", src,
           f"{len(vec)}\n{digest}\n{len(smap)}\n{msum}\n")
    # Growth/allocation proxy: capacity changes are O(log n).
    run_ok(tmp, "N40 vector growth allocation proxy",
           'import "std/vector.nx";\n' + """
let xs=Vector<long long>();
let caps=0; let last:long long=-1;
for j in range(0,10000) {
    xs.push(j);
    if xs.capacity()!=last { caps=caps+1; last=xs.capacity(); }
}
print(xs.length()); print(caps<=16); print(last>=10000);
let ys=Vector<long long>();
ys.reserve(5000);
let before=ys.capacity();
for j in range(0,5000) { ys.push(j); }
print(ys.capacity()==before);
""", "10000\ntrue\ntrue\ntrue\n")


def catalog():
    cat = (ROOT / "PROFILE_CATALOG.md").read_text()
    mods = sorted(str(p.relative_to(ROOT))
                  for p in (ROOT / "std").rglob("*.nx"))
    missing = [m for m in mods if f"`{m}`" not in cat]
    check(f"catalog covers all {len(mods)} std modules",
          not missing, f"missing {missing[:5]}")
    for level in ("supported", "optional", "experimental",
                  "internal"):
        check(f"catalog uses level {level}",
              f"| {level} |" in cat)
    contracts = (ROOT / "PROFILE_CONTRACTS.md").read_text()
    for word in ("ownership", "Result", "thread", "Linux"):
        check(f"contracts mention {word}",
              word.lower() in contracts.lower())


def main():
    with tempfile.TemporaryDirectory() as d:
        tmp = Path(d)
        s36(tmp)
        n23(tmp)
        n38(tmp)
        n39(tmp)
        n40(tmp)
    catalog()
    print(f"phase3_profiles: {checks - len(failures)}/{checks} "
          f"passed, {len(skips)} skipped")
    if failures:
        for f in failures:
            print("FAIL", f)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
