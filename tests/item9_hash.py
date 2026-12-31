#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Item 9 child B: HashMap load bound + stride-cluster fallback.

std/hashmap.nx now rehashes past 1/2 occupancy (was 3/4) and,
if a put probe runs past 64 slots (stride-clustered keys whose
low key_hash bits collide, e.g. multiples of the capacity),
flips once to an xor-fold finalizer and rebuilds. Iteration
order must stay dense insertion order with swap-remove holes,
exactly as before; these checks pin that against a Python
model, plus adversarial-key correctness (multiples of 2^21,
stride 1024, clustered, sequential, negative) including
remove/take/replace churn after the fallback has flipped and
clear/reuse afterwards. Timing is printed, not asserted tight:
the pre-change table needed ~0.5 s for the 20,000 multiples
case and ~1.9 s for 200,000 stride-1024 keys on the item 9
host (contended); the fallback cases run in milliseconds.
"""
import shutil
import subprocess
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
checks = 0
failures = []


def check(name, ok, detail=""):
    global checks
    checks += 1
    if not ok:
        failures.append(f"{name}: {detail}")


def build_run(tmp, name, src, timeout=120):
    p = tmp / "t.nx"
    p.write_text(src)
    exe = tmp / "tbin"
    if exe.exists():
        exe.unlink()
    r = subprocess.run(
        [str(ROOT / "nxc-self"), "build", str(p), "-O2", "-o", str(exe)],
        capture_output=True, text=True, timeout=timeout, cwd=ROOT)
    if r.returncode != 0:
        check(name, False, f"build rejected: {(r.stdout + r.stderr)[:400]}")
        return None, 0.0
    t0 = time.perf_counter()
    q = subprocess.run([str(exe)], capture_output=True, text=True,
                       timeout=timeout)
    dt = time.perf_counter() - t0
    if q.returncode != 0:
        check(name, False, f"rc={q.returncode} err={q.stderr[:300]!r}")
        return None, dt
    return q.stdout, dt


H = 'import "std/hashmap.nx";\n'

# Differential model: deterministic op mix over stride keys
# (multiples of 1024, both signs), checked op by op, with a
# final dense-order dump (key_at/value_at) so iteration order
# is compared exactly, including swap-remove holes.
MODEL = H + """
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
let it=m.indices();
while it.has_next() {
    let pos=it.next();
    print(m.key_at(pos),m.value_at(pos));
}
"""


def model_expected():
    keys, vals, index = [], [], {}
    out = []
    state = 471
    for _ in range(20000):
        state = state * 48271 % 2147483647
        k = (state % 211 - 105) * 1024
        op = state % 6
        if op in (0, 2):  # remove / take
            if k in index:
                i = index.pop(k)
                result = True if op == 0 else vals[i]
                last_k, last_v = keys.pop(), vals.pop()
                if i < len(keys):
                    keys[i], vals[i] = last_k, last_v
                    index[last_k] = i
            else:
                result = False if op == 0 else -1
            out.append(str(result).lower() if op == 0 else str(result))
        elif op == 1:
            out.append(str(vals[index[k]] if k in index else -1))
        else:
            if k in index:
                vals[index[k]] = state
                out.append("false")
            else:
                index[k] = len(keys)
                keys.append(k)
                vals.append(state)
                out.append("true")
        out.append(str(len(keys)))
    out.extend(f"{k} {v}" for k, v in zip(keys, vals))
    return "\n".join(out) + "\n"


# Adversarial: multiples of 2^21 all share home slot 0 under
# identity low bits. Put/get, replace, remove half (swap-remove
# repair under the flipped mix), reinsert, take, then clear
# and reuse with sequential keys (mix reset path).
ADV = H + """
let m=HashMap<long long,long long>();
let i:long long=0;
while i<20000 {m.put(i*2097152,i);i=i+1;}
print(m.length());
let s:long long=0;i=0;
while i<20000 {s=s+m.get_or(i*2097152,-1);i=i+1;}
print(s);
print(m.put(5*2097152,555),m.get_or(5*2097152,-1),m.length());
i=0;let removed:long long=0;
while i<20000 {if m.remove(i*2097152) {removed=removed+1;} i=i+2;}
print(removed,m.length(),m.contains(2097152),m.contains(2*2097152));
s=0;i=0;
while i<20000 {s=s+m.get_or(i*2097152,-1);i=i+1;}
print(s);
i=0;
while i<20000 {m.put(i*2097152,i*10);i=i+2;}
print(m.length(),m.get_or(4*2097152,-1),m.get_or(5*2097152,-1));
let t=m.take(7*2097152);
print(t.unwrap_or(-1),m.length(),m.contains(7*2097152));
m.clear();
print(m.length(),m.is_empty());
i=0;
while i<1000 {m.put(i,i*2);i=i+1;}
s=0;i=0;
while i<1000 {s=s+m.get_or(i,-1);i=i+1;}
print(m.length(),s);
"""


def adv_expected():
    n = 20000
    s_all = n * (n - 1) // 2
    # after removing even i, remaining odd i sum, minus 10000
    # misses at -1; key 5 was replaced by 555 before removal
    # (5 is odd, so it survives with value 555, not 5)
    s_odd = sum(range(1, n, 2)) - 5 + 555 - n // 2
    return (f"{n}\n{s_all}\nfalse 555 {n}\n{n // 2} {n // 2} "
            f"true false\n{s_odd}\n{n} 40 555\n7 {n - 1} false\n"
            f"0 true\n1000 {999 * 1000}\n")


# Stride 1024 at scale, clustered keys, sequential with
# reserve, and negative keys.
STRIDE = H + """
let m=HashMap<long long,long long>();
let i:long long=0;
while i<200000 {m.put(i*1024,i);i=i+1;}
let s:long long=0;i=0;
while i<200000 {s=s+m.get_or(i*1024,-1);i=i+1;}
print(m.length(),s);
let c=HashMap<long long,long long>();
i=0;
while i<50000 {c.put(i*16,i);i=i+1;}
s=0;i=0;
while i<50000 {s=s+c.get_or(i*16,-1);i=i+1;}
print(c.length(),s);
let q=HashMap<long long,long long>();
q.reserve(200000);
i=0;
while i<200000 {q.put(i-100000,i);i=i+1;}
s=0;i=0;
while i<200000 {s=s+q.get_or(i-100000,-1);i=i+1;}
print(q.length(),s,q.get_or(-100000,-1),q.get_or(99999,-1));
"""

STRING = H + """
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
"""


def string_expected():
    removed = len(range(0, 20000, 3))
    s = sum(i for i in range(20000) if i % 3 != 0) - removed
    return f"20000\n{removed} {20000 - removed}\n{s}\n"


with tempfile.TemporaryDirectory() as td:
    tmp = Path(td)
    shutil.copytree(ROOT / "std", tmp / "std",
                    ignore=shutil.ignore_patterns("*.o", "nx_host"))
    out, dt = build_run(tmp, "stride model", MODEL)
    check("stride model vs Python", out == model_expected(),
          "output mismatch")
    print(f"model {dt:.3f}s")
    out, dt = build_run(tmp, "adversarial multiples", ADV)
    check("adversarial multiples", out == adv_expected(),
          f"out={out!r} want={adv_expected()!r}")
    print(f"adversarial multiples {dt:.3f}s")
    out, dt = build_run(tmp, "stride/clustered/reserve", STRIDE)
    want = ("200000 19999900000\n50000 1249975000\n"
            "200000 19999900000 0 199999\n")
    check("stride/clustered/reserve", out == want,
          f"out={out!r} want={want!r}")
    print(f"stride {dt:.3f}s")
    out, dt = build_run(tmp, "string keys", STRING)
    check("string keys", out == string_expected(),
          f"out={out!r} want={string_expected()!r}")
    print(f"string {dt:.3f}s")

print(f"item9_hash: {checks - len(failures)}/{checks} checks passed")
for f in failures:
    print("FAIL", f)
raise SystemExit(1 if failures else 0)
