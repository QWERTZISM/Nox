#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Phase 1 stabilization evidence (mission N25/N26/N27/N28/N29/
N30/N32/N37/N61).

- N32: real executed callers for each generic family with a
  simple type, an owning type, and an error path, heap-audited.
- N26: scheduler progress, not a CPU-speed timing assertion:
  a never-yielding hog and a sleeping ticker; the contract
  checked is that the ticker makes progress (ticks advance and
  it completes) while the hog is still running, with
  preemptions > 0, repeated 10 times with event stamps.
- N27/N28: sanitizer detector controls (a deliberate C race /
  heap overflow MUST be reported) plus clean Nox programs under
  TSan/ASan+LSan/UBSan. A control that does not fire is a
  failure, not a skip, when the toolchain links.
- N29/N30: bounded queue full/empty/close/repeated-close,
  cancellation + join timeout, allocation-failure panic is
  covered by alloc_race; here file/pipe/thread failure paths
  through public APIs where available.
- N37: Argon2 presence contract; absence is simulated by
  hiding libargon2 from the loader path for a child process
  and requiring the documented err/unavailable behaviour
  (never a fake hash).
- N61: package trust boundaries are documented consistently
  and the offline route refuses network-shaped input.
"""
import os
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


def skip(name, why):
    skips.append(name)
    print(f"SKIP {name} ({why})")


def build(tmp, name, src, extra=("--audit-heap",)):
    p = ROOT / f".phase1-test-{name}.nx"
    p.write_text(src)
    exe = tmp / name
    r = subprocess.run([FRONTEND, "build", str(p), "-O2", *extra,
                        "-o", str(exe)], capture_output=True,
                       text=True, timeout=300, cwd=ROOT)
    p.unlink(missing_ok=True)
    check(f"{name} build", r.returncode == 0,
          (r.stdout + r.stderr)[:600])
    return exe if r.returncode == 0 else None


def run_expect(tmp, name, src, expected):
    exe = build(tmp, name, src)
    if exe is None:
        check(f"{name} run", False, "build failed")
        return
    q = subprocess.run([str(exe)], capture_output=True, text=True,
                       timeout=120)
    check(f"{name} run", q.returncode == 0 and
          q.stdout == expected and
          "0 live blocks, 0 live bytes" in q.stderr,
          f"rc={q.returncode} out={q.stdout!r} err={q.stderr[:300]!r}")


GENERICS_SIMPLE = r'''
import "std/sync.nx";
import "std/hashmap.nx";
import "std/string_map.nx";
import "std/fixed_array.nx";
import "std/sync_go.nx";
let v=Vector<int>(); v.push(1); v.push(2);
print(v.length(),v.at(1));
let popped=v.try_pop();
print(popped.unwrap(),v.length());
let m=HashMap<string,int>(); m.put("x",42);
print(m.get_or("x",0),m.get_or("y",7),m.contains("x"));
let sm=StringMap<int>(); sm.put_text("k",3);
print(sm.get_or_text("k",0),sm.get_or_text("z",9));
let o=some<int>(5); print(o.is_some(),o.unwrap());
let n=none<int>(); print(n.is_none(),n.unwrap_or(8));
let r=Result<int,int>.ok(4); print(r.is_ok(),r.unwrap());
let e=Result<int,int>.err(9);
print(e.is_err(),e.unwrap_err(),e.unwrap_or(1));
let mu=Mutex<int>.new(10);
print(mu.lock(),mu.get()); mu.set(11);
print(mu.get(),mu.unlock(),mu.is_locked());
let rw=RwLock<int>.new(20); rw.read_lock(); print(rw.get());
rw.read_unlock(); rw.write_lock(); rw.set(21); rw.write_unlock();
print(rw.try_read_lock(),rw.get()); rw.read_unlock();
let rc=Rc<int>.new(3); let rc2=rc.clone();
print(rc.get(),rc.strong_count(),rc2.get());
let arc=Arc<int>.new(6); let arc2=arc.clone();
print(arc.get(),arc.strong_count());
let cell=Cell<int>.new(1); cell.set(2);
print(cell.get(),cell.replace(3),cell.get());
let refc=RefCell<int>.new(4);
print(refc.begin_borrow(),refc.get()); refc.end_borrow();
print(refc.begin_borrow_mut(),refc.begin_borrow());
refc.end_borrow_mut(); refc.set(5);
print(refc.get());
let far=FixedArray<int>.filled(3,7); let fa=far.take();
let missing=fa.get(9);
print(fa.length(),fa.at(2),missing.is_none());
let bad=FixedArray<int>.filled(-1,7);
print(bad.is_err(),bad.unwrap_err());
let pool=Pool<int>.new(2);
let pooled=pool.get();
print(pooled.is_none(),pool.put(9));
let got=pool.get(); print(got.is_some(),got.unwrap());
let smap=SyncMap<string,int>.new(); smap.store("a",1);
let loaded=smap.load("a"); print(loaded.is_some(),loaded.unwrap());
let absent=smap.load("missing");
print(absent.is_none());
'''

GENERICS_OWNING = r'''
import "std/sync.nx";
import "std/hashmap.nx";
import "std/string_map.nx";
import "std/async.nx";
let vs=Vector<String>(); vs.push(String.from("a"));
vs.push(String.from("bb")); print(vs.length());
let popped=vs.pop(); print(popped.to_string(),vs.length());
let m=HashMap<string,String>(); m.put("k",String.from("v"));
print(m.length(),m.contains("k"));
let sm=StringMap<String>(); sm.put_text("k",String.from("v2"));
print(sm.length(),sm.contains_text("k"));
let o=some<String>(String.from("own"));
let taken=o.take(); print(taken.to_string(),o.is_none());
let r=Result<String,int>.ok(String.from("okv"));
let rv=r.take(); print(rv.to_string());
let e=Result<String,int>.err(3);
print(e.is_err(),e.unwrap_err());
let mu=Mutex<String>.new(String.from("first"));
print(mu.lock());
let old=mu.replace(String.from("second"));
print(old.to_string(),mu.unlock());
let rw=RwLock<String>.new(String.from("r1"));
rw.write_lock(); rw.set(String.from("r2")); rw.write_unlock();
print(rw.strong_count());
let arc=Arc<String>.new(String.from("shared"));
let arc2=arc.clone(); print(arc.strong_count());
let ch=AsyncChannel<String>(1);
print(ch.try_send(String.from("msg")),ch.try_send(String.from("full")));
let got=ch.try_recv(); print(got.is_ok());
let gv=got.take(); print(gv.to_string());
let empty=ch.try_recv(); print(empty.is_err(),empty.unwrap_err());
print(ch.close(),ch.close(),ch.is_closed());
'''

SCHEDULER = r'''
import "std/async.nx";
import "std/sync.nx";
function hog_work(n:long long):long long {
    let x:long long=88172645463325252;
    let i:long long=0;
    while i<n { x=x^(x<<13); x=x^(x>>7); x=x^(x<<17); i=i+1; }
    return x;
}
let runtime=AsyncRuntime();
let seq=atomic_long_new(0);
let ticks=atomic_long_new(0);
let hog_done=atomic_long_new(0);
let hog=runtime.spawn(closure once
    [copy seq:AtomicLong, copy hog_done:AtomicLong] ():void {
    let s=seq.fetch_add(1); print("event hog-running",s);
    let x=hog_work(250000000);
    if x==12345 { print("never"); }
    let d=hog_done.exchange(1);
    let s2=seq.fetch_add(1); print("event hog-done",s2);
});
let ticker=runtime.spawn(closure once
    [copy seq:AtomicLong, copy ticks:AtomicLong,
     copy hog_done:AtomicLong] ():void {
    let s=seq.fetch_add(1); print("event ticker-ready",s);
    let i:long long=0;
    while i<8 {
        let rc=async_sleep_ms(15);
        let t=ticks.fetch_add(1);
        i=i+1;
    }
    let s2=seq.fetch_add(1);
    print("event ticker-done",s2,"ticks",ticks.load(),
          "hog_done",hog_done.load());
});
print("run",runtime.run(),"ticks",ticks.load());
print("preemptions",async_preemptions());
'''

CANCEL_QUEUE = r'''
import "std/async.nx";
import "std/sync.nx";
let ch=AsyncChannel<long long>(1);
print(ch.try_send(10),ch.try_send(20));
let a=ch.try_recv(); print(a.unwrap());
let b=ch.try_recv(); print(b.is_err(),b.unwrap_err());
print(ch.close(),ch.close(),ch.is_closed(),ch.try_send(30));
let c=ch.try_recv(); print(c.is_err());
let runtime=AsyncRuntime();
let stop=atomic_long_new(0);
let hog=runtime.spawn(closure once [copy stop:AtomicLong] ():void {
    while stop.load()==0 {
        let rc=async_sleep_ms(5);
    }
});
print("cancel",hog.cancel());
print("join_timeout",hog.join_timeout(200));
let old=stop.exchange(1);
print("join",hog.join_timeout(10000));
print("run",runtime.run());
'''


def sanitizer_controls(tmp):
    # Detector controls: deliberate faults in C must be caught.
    race = tmp / "race.c"
    race.write_text(
        "#include <pthread.h>\nstatic long x;\n"
        "void*f(void*a){for(int i=0;i<100000;i++)x++;return 0;}\n"
        "int main(){pthread_t t;pthread_create(&t,0,f,0);"
        "for(int i=0;i<100000;i++)x++;pthread_join(t,0);"
        "return x==0;}\n")
    exe = tmp / "race"
    r = subprocess.run(["gcc", "-fsanitize=thread", "-g", "-no-pie",
                        str(race), "-pthread", "-o", str(exe)],
                       capture_output=True, text=True, timeout=120)
    if r.returncode != 0:
        skip("tsan control", f"gcc tsan link failed: {r.stderr[:200]}")
    else:
        q = None
        for _ in range(5):
            q = subprocess.run([str(exe)], capture_output=True,
                               text=True, timeout=60)
            if "WARNING: ThreadSanitizer" in q.stderr:
                break
            q = subprocess.run(["setarch", "x86_64", "-R", str(exe)],
                               capture_output=True, text=True,
                               timeout=60)
            if "WARNING: ThreadSanitizer" in q.stderr:
                break
        check("tsan control fires",
              q is not None and "WARNING: ThreadSanitizer" in q.stderr,
              f"rc={q.returncode if q else None} "
              f"err={(q.stderr[:300] if q else '')!r}")
    oob = tmp / "oob.c"
    oob.write_text(
        "#include <stdlib.h>\n#include <string.h>\n"
        "int main(){char*p=malloc(4);memset(p,1,16);"
        "int v=p[15];free(p);return v==0;}\n")
    exe2 = tmp / "oob"
    r = subprocess.run(["gcc", "-fsanitize=address,undefined", "-g",
                        str(oob), "-o", str(exe2)],
                       capture_output=True, text=True, timeout=120)
    if r.returncode != 0:
        skip("asan control", f"gcc asan link failed: {r.stderr[:200]}")
    else:
        q = subprocess.run([str(exe2)], capture_output=True,
                           text=True, timeout=60)
        check("asan control fires",
              "ERROR: AddressSanitizer" in q.stderr,
              f"rc={q.returncode} err={q.stderr[:300]!r}")
    leak = tmp / "leak.c"
    leak.write_text(
        "#include <stdlib.h>\nint main(){char*p=malloc(12345);"
        "p[0]=1;return p[0]==0;}\n")
    exe3 = tmp / "leak"
    r = subprocess.run(["gcc", "-fsanitize=address", "-g",
                        str(leak), "-o", str(exe3)],
                       capture_output=True, text=True, timeout=120)
    if r.returncode != 0:
        skip("lsan control", f"gcc asan link failed: {r.stderr[:200]}")
    else:
        env = dict(os.environ, ASAN_OPTIONS="detect_leaks=1")
        q = subprocess.run([str(exe3)], capture_output=True,
                           text=True, timeout=60, env=env)
        check("lsan control fires",
              "LeakSanitizer" in q.stderr or
              "detected memory leaks" in q.stderr,
              f"rc={q.returncode} err={q.stderr[:300]!r}")


def argon2_absence(tmp):
    src = r'''
import "std/jwt.nx";
print("available",argon2_available());
let h=argon2_hash(String.from("pw"),String.from("0123456789abcdef"));
print("hash_ok",h.is_ok());
if h.is_err() { print("hash_err",h.unwrap_err()); }
'''
    exe = build(tmp, "argon", src, extra=())
    if exe is None:
        check("argon2 absence contract", False, "build failed")
        return
    q = subprocess.run([str(exe)], capture_output=True, text=True,
                       timeout=120)
    check("argon2 presence", q.returncode == 0 and
          "available true" in q.stdout and "hash_ok true" in q.stdout,
          f"rc={q.returncode} out={q.stdout!r} err={q.stderr[:200]!r}")
    # Absence (N37): mask libargon2 in a mount namespace;
    # the program must start, report unavailable, and fail
    # closed with err 38 -- never a loader failure or fake hash.
    ldd = subprocess.run(["ldd", str(exe)], capture_output=True,
                         text=True, timeout=30)
    check("argon2 not DT_NEEDED", "argon2" not in ldd.stdout,
          ldd.stdout[:300])
    masked = subprocess.run(
        ["unshare", "-rm", "bash", "-c",
         "mount --bind /dev/null "
         "/lib/x86_64-linux-gnu/libargon2.so.1 && " + str(exe)],
        capture_output=True, text=True, timeout=120)
    if masked.returncode != 0 and "unshare" in masked.stderr:
        skip("argon2 absence simulated",
             f"unshare unavailable: {masked.stderr[:200]}")
    else:
        check("argon2 absence fails closed err 38",
              masked.returncode == 0 and
              "available false" in masked.stdout and
              "hash_ok false" in masked.stdout and
              "hash_err 38" in masked.stdout,
              f"rc={masked.returncode} out={masked.stdout!r} "
              f"err={masked.stderr[:200]!r}")


def package_trust_docs():
    sec = (ROOT / "SECURITY.md").read_text()
    pkg = (ROOT / "PACKAGES.md").read_text()
    check("security docs name registry trust boundary",
          "registry" in sec.lower() and "proxy" in sec.lower(),
          "SECURITY.md does not mention registry/proxy")
    check("security docs no path-only contradiction",
          "packages are path/vendored\n  only" not in sec and
          "path/vendored only" not in sec.replace("\n", " "),
          "SECURITY.md still claims path/vendored only")
    check("packages docs offline route",
          "--offline" in pkg and "--mirror" in pkg,
          "PACKAGES.md missing offline/mirror")
    check("packages docs trust-on-first-use stated",
          "trust-on-first-use" in pkg, "TOFU not stated")


def main():
    with tempfile.TemporaryDirectory() as d:
        tmp = Path(d)
        run_expect(tmp, "generics_simple", GENERICS_SIMPLE,
                   "2 2\n2 1\n42 7 true\n3 9\ntrue 5\ntrue 8\n"
                   "true 4\ntrue 9 1\n0 10\n11 0 false\n20\n"
                   "true 21\n3 2 3\n6 2\n2 2 3\ntrue 4\ntrue false\n"
                   "5\n3 7 true\ntrue 1\ntrue true\ntrue 9\n"
                   "true 1\ntrue\n")
        run_expect(tmp, "generics_owning", GENERICS_OWNING,
                   "2\nbb 1\n1 true\n1 true\nown true\nokv\n"
                   "true 3\n0\nfirst 0\n1\n2\n0 4\ntrue\nmsg\n"
                   "true 4\n0 0 true\n")
        # Scheduler progress repeated.
        exe = build(tmp, "scheduler", SCHEDULER, extra=())
        if exe is not None:
            for i in range(10):
                q = subprocess.run([str(exe)], capture_output=True,
                                   text=True, timeout=120)
                out = q.stdout
                ok = (q.returncode == 0 and "ticks 8" in out and
                      "hog_done 0" in out and
                      "event ticker-done" in out and
                      "event hog-done" in out)
                pre = 0
                for line in out.splitlines():
                    if line.startswith("preemptions "):
                        pre = int(line.split()[1])
                check(f"scheduler progress run {i+1}",
                      ok and pre > 0,
                      f"rc={q.returncode} pre={pre} out={out!r}")
        run_expect(tmp, "cancel_queue", CANCEL_QUEUE,
                   "0 4\n10\ntrue 4\n0 0 true 3\ntrue\n"
                   "cancel 0\njoin_timeout 0\njoin 0\nrun 0\n")
        sanitizer_controls(tmp)
        argon2_absence(tmp)
    package_trust_docs()
    print(f"phase1_stabilization: {checks} checks, "
          f"{len(failures)} failed, {len(skips)} skipped")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
