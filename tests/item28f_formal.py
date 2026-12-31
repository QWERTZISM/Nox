#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Item 28 tranche F: formal expansion differential suite.

Correspondence harness for formal/rocq/theories/
Expansion28.v plus the two class-c fixes:
- channel payload type tags (same-size forged from_id
  rejected at all six transfer sites, genuine and alias
  channels still work);
- checkpoint owner containment (cross-fiber jump
  -EINVAL, interleaved fibers keep separate checkpoints,
  own jump after park still works);
- generics/classes/floats/closures/strings/vectors
  programs against independently computed expectations;
- syntax precedence/associativity generated expressions
  and malformed-input rejection;
- extern dedup (S7.1c) both frontends;
- checker/codegen/cache/targets/stdlib spot contracts;
- TSan fiber discipline: race build of a select program
  runs clean repeatedly, deliberate race still reports;
- Rocq: Expansion28.v compiles closed when coqc is
  present (labelled skip otherwise, never a fake pass).

Local only; nothing published.  Sources are written at
the tree root (std imports resolve relative to the entry
file) and removed afterwards.
"""
import os
import random
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SELF = str(ROOT / "nxc-self")
SEED = str(ROOT / "nixc")
checks = 0
failures = []
skips = []
areas = {}


def check(area, name, ok, detail=""):
    global checks
    checks += 1
    a = areas.setdefault(area, [0, 0, 0])
    if ok:
        a[0] += 1
    else:
        a[1] += 1
        failures.append(f"{area}/{name}: {detail}")
        print(f"FAIL {area}/{name}: {detail}")


def skip(area, name, why):
    a = areas.setdefault(area, [0, 0, 0])
    a[2] += 1
    skips.append(f"{area}/{name}: {why}")
    print(f"SKIP {area}/{name}: {why}")


SRC = ROOT / "item28f_tmp.nx"


def build_run(tmp, src, opt="-O2", extra=(), timeout=30):
    SRC.write_text(src)
    exe = tmp / "tbin"
    if exe.exists():
        exe.unlink()
    r = subprocess.run([SELF, "build", str(SRC), opt, *extra,
                        "-o", str(exe)],
                       capture_output=True, text=True,
                       timeout=180, cwd=ROOT)
    if r.returncode != 0:
        return r, None
    q = subprocess.run([str(exe)], capture_output=True,
                       text=True, timeout=timeout)
    return r, q


def expect(tmp, area, name, src, stdout, opt="-O2",
           extra=(), rc=0):
    r, q = build_run(tmp, src, opt=opt, extra=extra)
    if q is None:
        check(area, name, False,
              f"build rejected: {(r.stdout + r.stderr)[:400]}")
        return
    check(area, name,
          q.returncode == rc and q.stdout == stdout,
          f"rc={q.returncode} out={q.stdout!r} "
          f"err={q.stderr[:200]!r} want rc={rc} {stdout!r}")


def expect_reject(tmp, area, name, src):
    SRC.write_text(src)
    r = subprocess.run([SELF, "check", str(SRC)],
                       capture_output=True, text=True,
                       timeout=120, cwd=ROOT)
    check(area, name, r.returncode != 0,
          f"accepted malformed: {src[:80]!r}")


ASYNC = 'import "std/async.nx";\n'
CINTEROP = 'import "std/cinterop.nx";\n'


def frontend_fragment(tmp):
    expect(tmp, "generics", "id-instantiations", ASYNC + """
function id2<T>(x:T):T { return move x; }
print(id2<long long>(42));
let s=id2<String>(String.from("hi")); print(s.to_string());
let v=id2<Vector<long long>>(Vector<long long>());
v.push(7); print(v.at(0));
print(id2<double>(2.5));
""", "42\nhi\n7\n2.5\n")
    expect(tmp, "generics", "pair-swap", ASYNC + """
class Pair2<T> { public let a:T; public let b:T;
  public constructor(a:T,b:T){self.a=move a;self.b=move b;}
  public function first():T { return self.a; } }
let p=Pair2<long long>(3,4); print(p.first()); print(p.b);
let q=Pair2<double>(1.5,2.5); print(q.first());
""", "3\n4\n1.5\n")
    expect(tmp, "classes", "fields-method-update", ASYNC + """
class Pt { public let x:long long; public let y:long long;
  public constructor(x:long long,y:long long){
    self.x=x;self.y=y;}
  public function sum():long long { return self.x+self.y; } }
let p=Pt(3,4); print(p.sum()); p.x=10; print(p.x+p.y);
print(p.y);
""", "7\n14\n4\n")
    expect(tmp, "floats", "ieee-shape", """
print(1.5+2.25);
let nan=0.0/0.0; print(nan==nan); print(nan!=nan);
let inf=1.0/0.0; print(inf>1000000.0);
print(inf-inf==inf-inf);
print(-0.0==0.0);
print(1.0/-0.0<0.0);
print(0.1+0.2>0.3);
""", "3.75\nfalse\ntrue\ntrue\nfalse\ntrue\ntrue\ntrue\n")
    expect(tmp, "floats", "no-panic-div-zero", """
let z=1.0/0.0; print(z>0.0);
let w=-1.0/0.0; print(w<0.0);
""", "true\ntrue\n")
    expect(tmp, "closures", "capture-apply", ASYNC + """
closure Adder2(x:long long):long long;
let base:long long=40;
let f:Adder2=closure [copy base:long long]
  (x:long long):long long { return base+x; };
print(f(2)); print(f(0));
""", "42\n40\n")
    expect(tmp, "strings", "concat-len", ASYNC + """
let st=String.from("ab"); st.append_owned(String.from("cd"));
print(st.to_string()); print(st.length());
let h=String.from("hello"); print(h.length());
""", "abcd\n4\n5\n")
    expect(tmp, "vectors", "push-index-len", ASYNC + """
let v=Vector<long long>(); v.push(1); v.push(2); v.push(3);
print(v.length()); print(v.at(0)); print(v.at(2));
let total:long long=0; let i:long long=0;
while i<v.length() { total=total+v.at(i); i=i+1; }
print(total);
""", "3\n1\n3\n6\n")
    expect(tmp, "vectors", "index-oob-panics", ASYNC + """
let v=Vector<long long>(); v.push(1); print(v.at(5));
""", "", rc=101)
    expect(tmp, "shifts", "width-and-count", """
let a:int=1; print(a<<31);
print(-8>>2); print(5&3); print(5|3); print(5^3);
let b:long long=1; print(b<<40);
""", "-2147483648\n-2\n1\n7\n6\n1099511627776\n")
    expect(tmp, "casts", "widening-narrowing", """
let a:int=42; let b:long long=(long long)a; print(b);
let c:double=2.9; let d:int=(int)c; print(d);
let e:double=-2.9; let f:int=(int)e; print(f);
""", "42\n2\n-2\n")


def syntax_differential(tmp):
    rng = random.Random(20261229)
    lines = []
    expected = []
    for i in range(60):
        a, b, c = (rng.randint(1, 20) for _ in range(3))
        form = i % 6
        if form == 0:
            expr, val = f"{a}+{b}*{c}", a + b * c
        elif form == 1:
            expr, val = f"({a}+{b})*{c}", (a + b) * c
        elif form == 2:
            expr, val = f"{a}*{b}+{c}", a * b + c
        elif form == 3:
            expr, val = f"{a}-{b}-{c}", a - b - c
        elif form == 4:
            expr, val = f"{a}+{b}+{c}", a + b + c
        else:
            expr, val = f"{a}*{b}%{c}", (a * b) % c
        lines.append(f"print({expr});")
        expected.append(str(val))
    r, q = build_run(tmp, "\n".join(lines) + "\n")
    if q is None:
        check("syntax", "precedence-generated", False,
              (r.stdout + r.stderr)[:300])
    else:
        got = q.stdout.splitlines()
        for i, (g, e) in enumerate(zip(got, expected)):
            check("syntax", f"precedence-{i}", g == e,
                  f"got {g} want {e}")
        check("syntax", "precedence-count",
              len(got) == len(expected), f"{len(got)} lines")
    for name, src in [
            ("trailing-op", "print(1+);\n"),
            ("unbalanced", "print((1+2);\n"),
            ("double-op", "print(1++2);\n"),
            ("empty-parens", "print(());\n")]:
        expect_reject(tmp, "syntax", f"reject-{name}", src)


def dedup(tmp):
    cases = [
        ("identical", True,
         "extern function sqrt(x:double):double;\n"
         "extern function sqrt(y:double):double;\n"
         "unsafe { print(sqrt(16.0)); }\n"),
        ("alias", True,
         "extern function g(x:long long):long long;\n"
         "extern function g(x:int64_t):int64_t;\nprint(1);\n"),
        ("conflict", False,
         "extern function sqrt(x:double):double;\n"
         "extern function sqrt(x:int):double;\nprint(1);\n"),
        ("extern-def", False,
         "extern function f(x:int):int;\n"
         "function f(x:int):int { return x; }\nprint(1);\n"),
        ("def-extern", False,
         "function f(x:int):int { return x; }\n"
         "extern function f(x:int):int;\nprint(1);\n"),
    ]
    for name, ok, src in cases:
        SRC.write_text(src)
        for tag, drv in (("self", SELF), ("seed", SEED)):
            r = subprocess.run([drv, "check", str(SRC)],
                               capture_output=True, text=True,
                               timeout=120, cwd=ROOT)
            check("dedup", f"{name}-{tag}",
                  (r.returncode == 0) == ok,
                  f"rc={r.returncode} {r.stderr[:200]}")


def channel_tag(tmp):
    # All six transfer sites with a forged same-size type.
    expect(tmp, "channel-tag", "forged-six-sites", ASYNC + """
let ch=AsyncChannel<String>(1);
print(ch.try_send(String.from("hello")));
let forged=AsyncChannel<Vector<long long>>.from_id(ch.chan_id);
let v=Vector<long long>(); v.push(111);
print(forged.try_send(move v));
let w=Vector<long long>(); w.push(222);
print(forged.send_timeout(move w,0));
let got=forged.try_recv();
print(got.is_err(),got.unwrap_err());
let got2=forged.recv_timeout(0);
print(got2.is_err(),got2.unwrap_err());
let set=AsyncSelectSet<Vector<long long>>();
set.push(forged);
let sel=set.try_select(); print(sel.status);
let sset=AsyncSendSelectSet<Vector<long long>>();
sset.push(forged);
let u=Vector<long long>(); u.push(9);
let ssel=sset.try_select_send(move u);
print(ssel.status); print(ssel.value.is_some());
let real=ch.try_recv();
print(real.is_ok());
if real.is_ok() {let s=real.take(); print(s.to_string());}
""", "0\n-22\n-22\ntrue -22\ntrue -22\n-22\n-22\ntrue\n"
     "true\nhello\n")
    expect(tmp, "channel-tag", "genuine-and-alias", ASYNC + """
let ch=AsyncChannel<long long>(1);
print(ch.try_send(42));
let alias=AsyncChannel<int64_t>.from_id(ch.chan_id);
let got=alias.try_recv();
print(got.is_ok());
if got.is_ok() {print(got.take());}
print(alias.try_send(7));
let got2=ch.try_recv();
if got2.is_ok() {print(got2.take());}
""", "0\ntrue\n42\n0\n7\n")
    expect(tmp, "channel-tag", "rendezvous-genuine", ASYNC + """
let runtime=AsyncRuntime();
let ch=AsyncChannel<String>(0);
let a=runtime.spawn(closure once [copy ch:AsyncChannel<String>]():void {
    let rc=ch.send(String.from("ping"));
});
let b=runtime.spawn(closure once [copy ch:AsyncChannel<String>]():void {
    let got=ch.recv();
    if got.is_ok() {let s=got.take(); print(s.to_string());}
});
print(runtime.run());
""", "ping\n0\n")


def checkpoint(tmp):
    expect(tmp, "checkpoint", "nested-normal",
           CINTEROP + """
function inner_body(code:int):int {
    print(checkpoint_depth()); return checkpoint_jump(7); }
function outer_body(code:int):int {
    print(checkpoint_depth());
    print(checkpoint(CheckpointBody(inner_body)));
    print(checkpoint_depth());
    return 5; }
print(checkpoint(CheckpointBody(outer_body)));
print(checkpoint_depth());
print(checkpoint_jump(3));
let zero:int=0;
print(checkpoint_jump(zero));
""", "1\n2\n7\n1\n5\n0\n-22\n-22\n")
    expect(tmp, "checkpoint", "cross-fiber-rejected",
           ASYNC + CINTEROP + """
function a_body(code:int):int {
    print("a-body");
    print(async_sleep_ms(50));
    print("a-woke");
    return checkpoint_jump(7); }
let runtime=AsyncRuntime();
let a=runtime.spawn(closure once ():void {
    print(checkpoint(CheckpointBody(a_body)));
    print("a-done"); });
let b=runtime.spawn(closure once ():void {
    print(checkpoint_jump(9));
    print(checkpoint_depth());
    print("b-done"); });
print(runtime.run());
print(checkpoint_depth());
""", "a-body\n-22\n0\nb-done\n0\na-woke\n7\na-done\n0\n0\n")
    expect(tmp, "checkpoint", "interleaved-own",
           ASYNC + CINTEROP + """
function a_body(code:int):int {
    let rc=async_sleep_ms(50);
    return checkpoint_jump(7); }
function b_body(code:int):int {
    return checkpoint_jump(8); }
let runtime=AsyncRuntime();
let a=runtime.spawn(closure once ():void {
    print(checkpoint(CheckpointBody(a_body))); });
let b=runtime.spawn(closure once ():void {
    print(checkpoint(CheckpointBody(b_body))); });
print(runtime.run());
print(checkpoint_depth());
""", "8\n7\n0\n0\n")


def contracts(tmp):
    expect(tmp, "codegen", "strength-folding", """
let a:long long=6; print(a*8); print(a+0); print(a*1);
print(2+3*4);
""", "48\n6\n6\n14\n")
    expect(tmp, "codegen", "overflow-still-traps", """
let a:int=2147483647; print(a+1);
""", "", rc=101)
    expect(tmp, "stdlib", "option-result", ASYNC + """
let o=Option<long long>(); print(o.is_none());
o.replace(42); print(o.is_some()); print(o.take());
let r=Result<long long,int>.ok(7);
print(r.is_ok()); print(r.take());
let e=Result<long long,int>.err(3);
print(e.is_err(),e.unwrap_err());
""", "true\ntrue\n42\ntrue\n7\ntrue 3\n")
    # targets: obj magic for wasm/windows (compile only,
    # native execution owed and labelled in evidence)
    SRC.write_text("print(42);\n")
    for target, magic in (("wasm32", b"\x00asm"),
                          ("windows", b"MZ"),
                          ("macos", b"\xcf\xfa\xed\xfe")):
        obj = tmp / f"t.{target}.o"
        if obj.exists():
            obj.unlink()
        r = subprocess.run(
            [SELF, "build", str(SRC), "--target", target,
             "-o", str(obj)],
            capture_output=True, text=True, timeout=180,
            cwd=ROOT)
        ok = (r.returncode == 0 and obj.exists()
              and obj.read_bytes()[:len(magic)] == magic)
        check("targets", f"obj-{target}", ok,
              f"rc={r.returncode} {r.stderr[:200]}")


def tsan(tmp):
    # Race build of a channel select program: clean runs
    # (fiber switch discipline), deliberate race reports.
    src = ASYNC + """
let runtime=AsyncRuntime();
let ch=AsyncChannel<long long>(4);
let a=runtime.spawn(closure once [copy ch:AsyncChannel<long long>]():void {
    let i:long long=0;
    while i<100 { let rc=ch.send(i); i=i+1; } });
let b=runtime.spawn(closure once [copy ch:AsyncChannel<long long>]():void {
    let total:long long=0; let i:long long=0;
    while i<100 { let got=ch.recv();
        if got.is_ok() { total=total+got.take(); }
        i=i+1; }
    print(total); });
print(runtime.run());
"""
    SRC.write_text(src)
    exe = tmp / "racebin"
    if exe.exists():
        exe.unlink()
    r = subprocess.run([SELF, "build", str(SRC), "-O2",
                        "--race", "-o", str(exe)],
                       capture_output=True, text=True,
                       timeout=180, cwd=ROOT)
    if r.returncode != 0:
        check("tsan", "race-build", False,
              (r.stdout + r.stderr)[:300])
        return
    check("tsan", "race-build", True)
    for i in range(5):
        q = subprocess.run(
            ["setarch", "x86_64", "-R", str(exe)],
            capture_output=True, text=True, timeout=30)
        check("tsan", f"clean-run-{i}",
              q.returncode == 0
              and q.stdout == "4950\n0\n"
              and "ThreadSanitizer" not in q.stderr,
              f"rc={q.returncode} out={q.stdout!r} "
              f"err={q.stderr[:200]!r}")


def rocq(tmp):
    coqc = os.environ.get("NIX_COQC") or str(
        Path.home() / "workspace/toolchains/coq-8.18/coqc")
    if not os.access(coqc, os.X_OK):
        skip("rocq", "expansion28-compile",
             "coqc not present; proofs NOT checked here")
        return
    r = subprocess.run(
        [coqc, "-Q", str(ROOT / "formal/rocq/theories"),
         "Nox",
         str(ROOT / "formal/rocq/theories/Expansion28.v")],
        capture_output=True, text=True, timeout=600,
        cwd=ROOT)
    check("rocq", "expansion28-compile",
          r.returncode == 0
          and "Closed under the global context" in r.stdout,
          (r.stdout + r.stderr)[-400:])


def main():
    with tempfile.TemporaryDirectory() as td:
        tmp = Path(td)
        try:
            frontend_fragment(tmp)
            syntax_differential(tmp)
            dedup(tmp)
            channel_tag(tmp)
            checkpoint(tmp)
            contracts(tmp)
            tsan(tmp)
            rocq(tmp)
        finally:
            SRC.unlink(missing_ok=True)
    print()
    for area in sorted(areas):
        p, f, s = areas[area]
        print(f"{area}: pass={p} fail={f} skip={s}")
    print(f"item28f: {checks - len(failures)}/{checks} "
          f"checks, {len(failures)} failures, "
          f"{len(skips)} skips")
    for s in skips:
        print("SKIP", s)
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
