#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Item 29: checkpoint contract (SEMANTICS S7.5).

Runtime containment (item 28-F) plus the item-29 checker
contract: a direct checkpoint_jump, or a call to a
may-jump function (direct call chain, module-scan
registry), while cleanup (defer/destructor/resource) is
live in the calling frame is rejected unless the call is
inside an explicit unsafe block or the resources are
dropped first. Literal jump code 0 and deferring a
jumping call are rejected. Indirect calls (callbacks,
methods, generics, closures, extern C) are not
propagated and remain the labelled trusted remainder;
same-stack frames holding locks/resources through such
indirect paths are the caller's setjmp contract.

Rocq model: formal/rocq/theories/Closure29.v.
Sources are written at the tree root (std imports resolve
relative to the entry file) and removed afterwards.
"""
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SELF = str(ROOT / "nxc-self")
SRC = ROOT / "item29_tmp.nx"
checks = 0
failures = []
areas = {}
CINTEROP = 'import "std/cinterop.nx";\n'
ASYNC = 'import "std/async.nx";\n'


def check(area, name, ok, detail=""):
    global checks
    checks += 1
    a = areas.setdefault(area, [0, 0])
    if ok:
        a[0] += 1
    else:
        a[1] += 1
        failures.append(f"{area}/{name}: {detail}")
        print(f"FAIL {area}/{name}: {detail}")


def build_run(tmp, src):
    SRC.write_text(src)
    exe = tmp / "tbin"
    exe.unlink(missing_ok=True)
    r = subprocess.run([SELF, "build", str(SRC), "-O2",
                        "-o", str(exe)],
                       capture_output=True, text=True,
                       timeout=180, cwd=ROOT)
    if r.returncode != 0:
        return r, None
    q = subprocess.run([str(exe)], capture_output=True,
                       text=True, timeout=30)
    return r, q


def expect(tmp, area, name, src, stdout):
    r, q = build_run(tmp, src)
    if q is None:
        check(area, name, False,
              f"build rejected: {(r.stdout + r.stderr)[:400]}")
        return
    check(area, name, q.returncode == 0 and q.stdout == stdout,
          f"rc={q.returncode} out={q.stdout!r} "
          f"err={q.stderr[:200]!r} want {stdout!r}")


def expect_reject(tmp, area, name, src, needle):
    SRC.write_text(src)
    r = subprocess.run([SELF, "check", str(SRC)],
                       capture_output=True, text=True,
                       timeout=180, cwd=ROOT)
    out = r.stdout + r.stderr
    check(area, name, r.returncode != 0 and needle in out,
          f"rc={r.returncode} out={out[:300]!r}")


def runtime(tmp):
    expect(tmp, "runtime", "nested-innermost", CINTEROP + """
function inner_body(code:int):int {
    print(checkpoint_depth()); return checkpoint_jump(7); }
function outer_body(code:int):int {
    print(checkpoint_depth());
    print(checkpoint(CheckpointBody(inner_body)));
    print(checkpoint_depth());
    return 5; }
print(checkpoint(CheckpointBody(outer_body)));
print(checkpoint_depth());
""", "1\n2\n7\n1\n5\n0\n")
    expect(tmp, "runtime", "no-checkpoint-and-dynamic-zero",
           CINTEROP + """
let zero:int=0;
print(checkpoint_jump(3));
print(checkpoint_jump(zero));
print(checkpoint_depth());
""", "-22\n-22\n0\n")
    expect(tmp, "runtime", "helper-jump-no-cleanup",
           CINTEROP + """
function helper():int { return checkpoint_jump(9); }
function body(code:int):int {
    let x:int=1;
    if x==1 { return helper(); }
    return 0; }
print(checkpoint(CheckpointBody(body)));
print(checkpoint_depth());
""", "9\n0\n")
    expect(tmp, "runtime", "depth-limit", CINTEROP + """
function dive(code:int):int {
    print(checkpoint_depth());
    if checkpoint_depth()>=8 {
        return checkpoint(CheckpointBody(dive));
    }
    return checkpoint(CheckpointBody(dive));
}
print(checkpoint(CheckpointBody(dive)));
print(checkpoint_depth());
""", "1\n2\n3\n4\n5\n6\n7\n8\n-7\n0\n")
    expect(tmp, "runtime", "cross-fiber-rejected",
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
    # Migration: with several workers a task may resume on
    # another worker; the jump then returns -EINVAL instead
    # of longjmping into a foreign stack (glibc jmp_buf
    # mangling is per-thread). Migration cannot be forced
    # deterministically from Nox, so this asserts the
    # safety property only: result is the jump code or
    # -22, depth is restored, process exits cleanly. The
    # rejection itself is modelled in Closure29.v
    # (cp_migrated_rejected) and the seam slot-thread check.
    expect(tmp, "runtime", "migration-safe-outcome",
           ASYNC + CINTEROP + """
function body(code:int):int {
    let i:int=0;
    while i<20 { let rc=async_sleep_ms(1); i=i+1; }
    return checkpoint_jump(7); }
print(async_set_workers(4));
let runtime=AsyncRuntime();
let a=runtime.spawn(closure once ():void {
    let r=checkpoint(CheckpointBody(body));
    print(r==7 || r==-22);
    print(checkpoint_depth()); });
print(runtime.run());
""", "0\ntrue\n0\n0\n")


def checker(tmp):
    expect_reject(tmp, "checker", "literal-zero",
                  CINTEROP + "print(checkpoint_jump(0));\n",
                  "non-zero")
    expect_reject(tmp, "checker", "cleanup-direct",
                  CINTEROP + """
function body(code:int):int {
    let s=String.from("x");
    return checkpoint_jump(7); }
print(checkpoint(CheckpointBody(body)));
""", "skip live cleanup")
    expect_reject(tmp, "checker", "defer-live-then-jump",
                  CINTEROP + """
function note():void { print("note"); }
function body(code:int):int {
    defer note();
    return checkpoint_jump(7); }
print(checkpoint(CheckpointBody(body)));
""", "skip live cleanup")
    expect_reject(tmp, "checker", "may-jump-helper",
                  CINTEROP + """
function helper():int { return checkpoint_jump(9); }
function body(code:int):int {
    let s=String.from("x");
    return helper(); }
print(checkpoint(CheckpointBody(body)));
""", "skip live cleanup")
    expect_reject(tmp, "checker", "may-jump-chain",
                  CINTEROP + """
function leaf():int { return checkpoint_jump(9); }
function mid():int { return leaf(); }
function body(code:int):int {
    let v=Vector<long long>(); v.push(1);
    return mid(); }
print(checkpoint(CheckpointBody(body)));
""", "skip live cleanup")
    expect_reject(tmp, "checker", "defer-jumping-call",
                  CINTEROP + """
function helper():void { let rc=checkpoint_jump(9); }
function body(code:int):int {
    defer helper();
    return 1; }
print(checkpoint(CheckpointBody(body)));
""", "defer of a checkpoint-jumping")
    expect_reject(tmp, "checker", "resource-param",
                  CINTEROP + """
function body2(s:String):int {
    return checkpoint_jump(7); }
function body(code:int):int {
    return body2(String.from("x")); }
print(checkpoint(CheckpointBody(body)));
""", "skip live cleanup")
    # Explicit unsafe acknowledgement: accepted, jump runs,
    # cleanup inside the body is skipped (documented).
    expect(tmp, "checker", "unsafe-ack-runs", CINTEROP + """
function body(code:int):int {
    let s=String.from("x");
    unsafe { return checkpoint_jump(7); } }
print(checkpoint(CheckpointBody(body)));
""", "7\n")
    # Dropping the resource first: accepted.
    expect(tmp, "checker", "drop-first-runs", CINTEROP + """
function body(code:int):int {
    let s=String.from("x");
    drop(s);
    return checkpoint_jump(7); }
print(checkpoint(CheckpointBody(body)));
""", "7\n")
    # Caller cleanup across checkpoint() itself is not
    # skipped: the jump lands in checkpoint and returns.
    expect(tmp, "checker", "caller-cleanup-preserved",
           CINTEROP + """
function note():void { print("cleanup"); }
function body(code:int):int {
    return checkpoint_jump(7); }
let s=String.from("keep");
defer note();
print(checkpoint(CheckpointBody(body)));
print(s.to_string());
""", "7\nkeep\ncleanup\n")
    # Scalar-only frames may jump without unsafe.
    expect(tmp, "checker", "scalar-frame-ok", CINTEROP + """
function body(code:int):int {
    let x:int=3; let y:double=1.5;
    if x==3 && y>1.0 { return checkpoint_jump(4); }
    return 0; }
print(checkpoint(CheckpointBody(body)));
""", "4\n")


def main():
    with tempfile.TemporaryDirectory() as td:
        tmp = Path(td)
        try:
            runtime(tmp)
            checker(tmp)
        finally:
            SRC.unlink(missing_ok=True)
    print()
    for area in sorted(areas):
        p, f = areas[area]
        print(f"{area}: pass={p} fail={f}")
    print(f"item29_checkpoint: "
          f"{checks - len(failures)}/{checks} checks, "
          f"{len(failures)} failures")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
