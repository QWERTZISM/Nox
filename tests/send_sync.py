#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Send/Sync proof (0.79): auto-derived marker traits for
structs/classes/enums/generics/closures/channels, T: Send and
T: Sync bounds, fiber/thread spawn and channel boundaries,
Mutex/RwLock/Atomic interior mutability, Rc/Local/Cell/RefCell/
RawPtr single-thread types, unsafe impl audit, diagnostics
naming the offending field/capture/type argument, adversarial
race programs rejected at compile time, and a TSan corpus.
Frontend-only: the C seed rejects impl/send syntax (SEMANTICS
S9), exactly like closures (0.77) and async (0.78).
"""
import os, shutil, signal, subprocess, sys, tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
FRONTEND = os.environ.get("NXC", str(ROOT / "nxc-self"))
SEED = str(ROOT / "nixc")
checks = 0
failures = []
skipped = []

def check(name, ok, detail=""):
    global checks
    checks += 1
    if not ok:
        failures.append(f"{name}: {detail}")

def skip(name, why):
    skipped.append(f"{name}: {why}")

def build(tmp, src, compiler=FRONTEND, opt="-O2", extra=()):
    p = tmp / "t.nx"; p.write_text(src)
    exe = tmp / "tbin"
    if exe.exists(): exe.unlink()
    r = subprocess.run([compiler, "build", str(p), opt, *extra,
                        "-o", str(exe)],
                       capture_output=True, text=True, timeout=120,
                       cwd=ROOT)
    return r, exe

def expect(tmp, name, src, stdout, opt="-O2", extra=()):
    r, exe = build(tmp, src, opt=opt, extra=extra)
    if r.returncode != 0:
        check(name, False, f"build rejected: {(r.stdout + r.stderr)[:400]}")
        return
    q = subprocess.run([str(exe)], capture_output=True, text=True,
                       timeout=30)
    check(name, q.returncode == 0 and q.stdout == stdout,
          f"rc={q.returncode} out={q.stdout!r} err={q.stderr!r} "
          f"want {stdout!r}")

def expect_audit(tmp, name, src, stdout):
    r, exe = build(tmp, src, extra=("--audit-heap",))
    if r.returncode != 0:
        check(name, False, f"build rejected: {(r.stdout + r.stderr)[:400]}")
        return
    q = subprocess.run([str(exe)], capture_output=True, text=True,
                       timeout=30)
    check(name, q.returncode == 0 and q.stdout == stdout and
          "0 live blocks, 0 live bytes" in q.stderr,
          f"rc={q.returncode} out={q.stdout!r} err={q.stderr!r}")

def expect_reject(tmp, name, src, needle, compiler=FRONTEND):
    r, _ = build(tmp, src, compiler=compiler)
    check(name, r.returncode != 0 and needle in (r.stdout + r.stderr),
          f"rc={r.returncode} out={(r.stdout + r.stderr)[:400]!r}")

def expect_signal(tmp, name, src, sig):
    r, exe = build(tmp, src)
    if r.returncode != 0:
        check(name, False, f"build rejected: {(r.stdout + r.stderr)[:400]}")
        return
    q = subprocess.run([str(exe)], capture_output=True, text=True,
                       timeout=30)
    check(name, q.returncode == (sig if sig > 64 else -sig),
          f"rc={q.returncode} want signal {sig} out={q.stdout!r}")

SYNC = 'import "std/sync.nx";\n'
ASYNC = 'import "std/async.nx";\n'
BOUNDS = """
function send_it<T:Send>(_x:T):void { print(1); }
function share_it<T:Sync>(_x:T):void { print(2); }
function send_share<T:Send & Sync>(_x:T):void { print(3); }
"""

def main():
    with tempfile.TemporaryDirectory() as d:
        tmp = Path(d)
        shutil.copytree(ROOT / "std", tmp / "std",
                        ignore=shutil.ignore_patterns("*.o"))

        # ---- derivation: scalars, String, Vector, enum, records
        expect(tmp, "derive scalars and collections", """
import "std/string.nx";
import "std/vector.nx";
import "std/option.nx";
import "std/outcome.nx";
struct Point { x:int; y:double; }
enum State { cold, warm }
class Ticket { public let id:int;
    public constructor(i:int){self.id=i;} }
""" + BOUNDS + """
send_it<int>(3);
send_it<bool>(true);
send_it<double>(1.5);
send_it<Point>(Point(1,2.0));
send_it<State>(State.warm);
send_it<String>(String.from("hi"));
send_it<Vector<long long>>(Vector<long long>());
send_it<Vector<String>>(Vector<String>());
send_it<Option<long long>>(some<long long>(4));
send_it<Result<String,int>>(Result<String,int>.ok(String.from("x")));
share_it<Point>(Point(1,2.0));
share_it<String>(String.from("hi"));
share_it<Vector<long long>>(Vector<long long>());
send_share<Ticket>(Ticket(7));
print(9);
""", "1\n" * 10 + "2\n2\n2\n3\n9\n")

        # ---- field offender named, nested path
        expect_reject(tmp, "struct string field offender", """
struct Holder { name:string; }
""" + BOUNDS + """
send_it<Holder>(Holder("x"));
""", "field `name` of `Holder`: `string` is not Send")
        expect_reject(tmp, "nested field path", SYNC + BOUNDS + """
class Inner { public let cell:Cell<long long>;
    public constructor(c:Cell<long long>){self.cell=move c;} }
class Outer { public let inner:Inner;
    public constructor(i:Inner){self.inner=move i;} }
share_it<Outer>(Outer(Cell<long long>.new(1)));
""", "field `inner` of `Outer`: field `cell` of `Inner`: "
     "`Cell<long long>` is not Sync")
        expect_reject(tmp, "vector element offender", SYNC + BOUNDS + """
send_it<Vector<Rc<long long>>>(Vector<Rc<long long>>());
""", "element type of `Vector<Rc<long long>>`")
        expect_reject(tmp, "enum payload offender", SYNC + """
import "std/option.nx";
import "std/outcome.nx";
""" + BOUNDS + """
send_it<Option<Rc<long long>>>(none<Rc<long long>>());
""", "not Send")
        expect_reject(tmp, "result payload offender", SYNC + """
import "std/outcome.nx";
""" + BOUNDS + """
share_it<Result<long long,Cell<long long>>>(
    Result<long long,Cell<long long>>.ok(1));
""", "not Sync")

        # ---- generic T: bound required and propagated
        expect(tmp, "generic bound propagation", SYNC + """
function relay<T:Send>(x:T):void {
    let sent=assert_send<T>(move x);
    print(5);
}
relay<long long>(1);
relay<Mutex<long long>>(Mutex<long long>.new(2));
""", "5\n5\n")
        expect_reject(tmp, "generic instantiation offender",
                      SYNC + BOUNDS + """
send_it<Rc<long long>>(Rc<long long>.new(1));
""", "`Rc<long long>` is not Send (explicit !Send impl for Rc)")
        expect_reject(tmp, "record generic bound", SYNC + """
class Box<T:Send> { public let value:T;
    public constructor(v:T){self.value=move v;} }
let b=Box<Rc<long long>>(Rc<long long>.new(1));
print(1);
""", "does not satisfy Send")
        expect_reject(tmp, "unknown bound name", """
function f<T:Sendd>(x:T):void { print(1); }
print(1);
""", "unknown type constraint")

        # ---- closures: captures decide, named markers
        expect(tmp, "closure capture derivation", SYNC + BOUNDS + """
closure send Adder(x:int):int;
let base:int=40;
let f=closure [copy base:int] (x:int):int { return x+base; };
print(f(2));
let g:Adder=closure [copy base:int] (x:int):int { return x+base; };
print(g(2));
send_it<Adder>(move g);
""", "42\n42\n1\n")
        expect_reject(tmp, "closure rc capture into send type",
                      SYNC + """
closure once send Job():void;
let rc=Rc<long long>.new(3);
let job:Job=closure once [move rc:Rc<long long>] ():void {
    print(rc.get());
};
job();
""", "closure captures are not Send for `Job`")
        expect_reject(tmp, "unmarked named closure not send", """
closure once Job():void;
""" + BOUNDS + """
let job:Job=closure once ():void { print(1); };
send_it<Job>(move job);
""", "not declared `closure send`")
        # borrow-capture env derivation via a generic bound on the
        # inferred type is not nameable; the spawn path below is
        # the real boundary. Direct check: erasure already rejects.
        expect_reject(tmp, "borrow capture erasure", """
closure once send Job():void;
let n:int=0;
let job:Job=closure once [borrow n:int] ():void { print(n); };
job();
""", "borrow")
        expect_reject(tmp, "fnmut not sync", SYNC + BOUNDS + """
closure mut sync Counter():int;
let n:int=0;
let c:Counter=closure mut [copy n:int] ():int { n=n+1; return n; };
share_it<Counter>(move c);
""", "FnMut closure is not Sync")

        # ---- spawn and channel boundaries (fibers)
        expect_audit(tmp, "spawn atomic shared", SYNC + ASYNC + """
let runtime=AsyncRuntime();
let counter=atomic_long_new(0);
let a=runtime.spawn(closure once [copy counter:AtomicLong] ():void {
    let old=counter.fetch_add(20);
});
let b=runtime.spawn(closure once [copy counter:AtomicLong] ():void {
    let old=counter.fetch_add(22);
});
print(runtime.run());
print(counter.load());
counter.close();
""", "0\n42\n")
        expect_reject(tmp, "spawn rc capture rejected", SYNC + ASYNC + """
let runtime=AsyncRuntime();
let rc=Rc<long long>.new(3);
let task=runtime.spawn(closure once [move rc:Rc<long long>] ():void {
    print(rc.get());
});
print(runtime.run());
""", "capture `rc`: `Rc<long long>` is not Send")
        expect_reject(tmp, "spawn string capture rejected",
                      ASYNC + """
let runtime=AsyncRuntime();
let name="Nox";
let task=runtime.spawn(closure once [copy name:string] ():void {
    print(name);
});
print(runtime.run());
""", "`string` is not Send")
        expect_audit(tmp, "channel string payload owned", ASYNC + """
import "std/string.nx";
let runtime=AsyncRuntime();
let ch=AsyncChannel<String>(1);
let task=runtime.spawn(closure once [copy ch:AsyncChannel<String>] ():void {
    let sent=ch.send(String.from("hi"));
});
print(runtime.run());
let got=ch.recv();
let value=got.take();
print(value.to_string());
""", "0\nhi\n")
        expect_reject(tmp, "channel rc payload rejected",
                      SYNC + ASYNC + """
let ch=AsyncChannel<Rc<long long>>(1);
let rc=Rc<long long>.new(3);
let r=ch.send(move rc);
print(r);
""", "Send boundary violated at channel boundary "
     "(AsyncChannel<T>.send)")
        expect_reject(tmp, "channel legacy string rejected", ASYNC + """
let ch=AsyncChannel<string>(1);
let r=ch.send("hi");
print(r);
""", "`string` is not Send")
        expect_reject(tmp, "channel recv rc rejected", SYNC + ASYNC + """
let ch=AsyncChannel<Rc<long long>>(1);
let got=ch.recv();
print(got.is_ok());
""", "channel boundary (AsyncChannel<T>.recv)")
        expect_reject(tmp, "select rc payload rejected",
                      SYNC + ASYNC + """
let chans=Vector<AsyncChannel<Rc<long long>>>();
chans.push(AsyncChannel<Rc<long long>>(1));
let picked=async_select<Rc<long long>>(chans,0);
print(picked.status);
""", "does not satisfy Send")

        # ---- thread spawn boundary
        expect(tmp, "thread spawn callback", """
import "std/threads.nx";
static let total:int=0;
function w(index:int):void {
    mutex_lock(0); total=total+1; mutex_unlock(0);
}
print(parallel_run(4,Worker(w)));
print(total);
""", "0\n4\n")
        expect_reject(tmp, "queue rc payload rejected", SYNC + """
import "std/nx/queue.nx";
let q=PyQueue<Rc<long long>>(0);
let r=q.put(Rc<long long>.new(1),-1);
print(r.is_ok());
""", "channel boundary (PyQueue<T>.put)")

        # ---- Mutex / RwLock / Atomic runtime + classification
        expect_audit(tmp, "mutex rwlock atomic runtime", SYNC + """
let counter=atomic_long_new(40);
print(counter.fetch_add(2));
print(counter.compare_exchange(42,7));
print(counter.load());
counter.close();
let flag=atomic_bool_new(false);
print(flag.exchange(true));
print(flag.load());
flag.close();
let mutex=Mutex<long long>.new(10);
let other=mutex.clone();
print(mutex.lock());
mutex.set(32);
print(mutex.unlock());
print(other.lock());
print(other.get()+10);
print(other.unlock());
print(mutex.strong_count());
let rw=RwLock<long long>.new(5);
rw.read_lock();
print(rw.get());
rw.read_unlock();
rw.write_lock();
rw.set(6);
print(rw.get());
rw.write_unlock();
print(rw.try_write_lock());
rw.write_unlock();
""", "40\ntrue\n7\nfalse\ntrue\n0\n0\n0\n42\n0\n2\n5\n6\ntrue\n")
        expect(tmp, "mutex sync classification", SYNC + BOUNDS + """
send_share<Mutex<long long>>(Mutex<long long>.new(1));
send_share<Mutex<String>>(Mutex<String>.new(String.from("x")));
send_share<RwLock<long long>>(RwLock<long long>.new(1));
send_share<AtomicLong>(atomic_long_new(1));
send_share<Arc<long long>>(Arc<long long>.new(1));
print(9);
""", "3\n3\n3\n3\n3\n9\n")
        expect_reject(tmp, "mutex rc payload not send", SYNC + BOUNDS + """
send_it<Mutex<Rc<long long>>>(Mutex<Rc<long long>>.new(
    Rc<long long>.new(1)));
""", "does not satisfy the Send bound of the unsafe impl")
        expect_reject(tmp, "rwlock cell not sync", SYNC + BOUNDS + """
share_it<RwLock<Cell<long long>>>(
    RwLock<Cell<long long>>.new(Cell<long long>.new(1)));
""", "does not satisfy the Sync bound of the unsafe impl")
        expect_reject(tmp, "arc cell not send", SYNC + BOUNDS + """
send_it<Arc<Cell<long long>>>(
    Arc<Cell<long long>>.new(Cell<long long>.new(1)));
""", "does not satisfy the Sync bound of the unsafe impl")
        expect_signal(tmp, "mutex get without lock traps", SYNC + """
let mutex=Mutex<long long>.new(1);
print(mutex.get());
""", 101)
        expect_audit(tmp, "mutex move-only payload", SYNC + """
class Ticket { public let id:int;
    public constructor(i:int){self.id=i;}
    destructor(){print("drop",self.id);} }
let mutex=Mutex<Ticket>.new(Ticket(7));
print(mutex.lock());
let old=mutex.replace(Ticket(8));
print(old.id);
print(mutex.unlock());
""", "0\n7\n0\ndrop 7\ndrop 8\n")

        # ---- Rc / Arc / Cell / RefCell / Local / RawPtr
        expect_audit(tmp, "rc arc cell runtime", SYNC + """
let rc=Rc<long long>.new(3);
let rc2=rc.clone();
print(rc.get()+rc2.get());
print(rc.strong_count());
print(rc.replace_if_unique(9));
let arc=Arc<long long>.new(4);
let arc2=arc.clone();
print(arc.get()+arc2.get());
print(arc.strong_count());
let cell=Cell<long long>.new(1);
cell.set(2);
print(cell.replace(5));
print(cell.get());
let refcell=RefCell<long long>.new(10);
print(refcell.begin_borrow());
print(refcell.begin_borrow_mut());
print(refcell.get());
refcell.end_borrow();
print(refcell.begin_borrow_mut());
refcell.end_borrow_mut();
refcell.set(11);
print(refcell.get());
let local=Local<long long>.new(9);
print(local.get());
let ptr=RawPtr<long long>.new(0);
print(ptr.is_null());
""", "6\n2\nfalse\n8\n2\n2\n5\ntrue\nfalse\n10\ntrue\n11\n9\ntrue\n")
        expect_reject(tmp, "rc not sync", SYNC + BOUNDS + """
share_it<Rc<long long>>(Rc<long long>.new(1));
""", "`Rc<long long>` is not Sync")
        expect_reject(tmp, "cell not sync but send", SYNC + BOUNDS + """
share_it<Cell<long long>>(Cell<long long>.new(1));
""", "`Cell<long long>` is not Sync")
        expect(tmp, "cell is send", SYNC + BOUNDS + """
send_it<Cell<long long>>(Cell<long long>.new(1));
send_it<RefCell<long long>>(RefCell<long long>.new(1));
""", "1\n1\n")
        expect_reject(tmp, "local not send", SYNC + BOUNDS + """
send_it<Local<long long>>(Local<long long>.new(1));
""", "`Local<long long>` is not Send")
        expect_reject(tmp, "rawptr not send", SYNC + BOUNDS + """
send_it<RawPtr<long long>>(RawPtr<long long>.new(4096));
""", "`RawPtr<long long>` is not Send")
        expect_reject(tmp, "rawptr field offender", SYNC + BOUNDS + """
struct Handle { ptr:RawPtr<long long>; }
send_it<Handle>(Handle(RawPtr<long long>.new(4096)));
""", "field `ptr` of `Handle`")
        expect_audit(tmp, "rc destructor exactly once", SYNC + """
class Ticket { public let id:int;
    public constructor(i:int){self.id=i;}
    destructor(){print("drop",self.id);} }
let rc=Rc<Ticket>.new(Ticket(7));
let rc2=rc.clone();
print(rc.strong_count());
""", "2\ndrop 7\n")
        expect_audit(tmp, "arc destructor exactly once", SYNC + """
class Ticket { public let id:int;
    public constructor(i:int){self.id=i;}
    destructor(){print("drop",self.id);} }
let arc=Arc<Ticket>.new(Ticket(8));
let arc2=arc.clone();
print(arc.strong_count());
""", "2\ndrop 8\n")

        # ---- unsafe impl: syntax, audit, duplicates
        expect(tmp, "unsafe impl accepted and audited", """
class Foo { public let v:long long;
    public constructor(v:long long){self.v=v;} }
unsafe impl Send for Foo;
unsafe impl Sync for Foo;
""" + BOUNDS + """
send_share<Foo>(Foo(1));
""", "3\n", extra=("--audit-send-sync",))
        r, _ = build(tmp, SYNC + "print(1);\n",
                     extra=("--audit-send-sync",))
        out = r.stdout + r.stderr
        check("audit lists std impls",
              r.returncode == 0 and
              "unsafe impl<T:Send> Send for Mutex<T>;" in out and
              "impl<T> !Send for Rc<T>;" in out and
              "send-sync audit:" in out, out[:400])
        expect_reject(tmp, "positive impl requires unsafe", """
class Foo { public let v:long long;
    public constructor(v:long long){self.v=v;} }
impl Send for Foo;
print(1);
""", "positive Send impl requires unsafe")
        expect_reject(tmp, "duplicate impl rejected", """
class Foo { public let v:long long;
    public constructor(v:long long){self.v=v;} }
unsafe impl Send for Foo;
unsafe impl Send for Foo;
print(1);
""", "duplicate Send impl for `Foo`")
        expect_reject(tmp, "impl unknown type", """
unsafe impl Send for Missing;
print(1);
""", "is not a declared type")
        expect_reject(tmp, "impl non-marker trait", """
class Foo { public let v:long long;
    public constructor(v:long long){self.v=v;} }
unsafe impl Clone for Foo;
print(1);
""", "only Send and Sync marker impls")
        expect_reject(tmp, "generic impl args must match", SYNC + """
unsafe impl<T> Send for Rc<long long>;
print(1);
""", "must name its type parameters")
        # A user unsafe impl can lie; the audit is the record.
        expect(tmp, "unsafe impl overrides derivation", SYNC + BOUNDS + """
class Sneaky { public let rc:Rc<long long>;
    public constructor(v:long long){self.rc=Rc<long long>.new(v);} }
unsafe impl Send for Sneaky;
send_it<Sneaky>(Sneaky(1));
""", "1\n")

        # ---- adversarial races rejected at compile time
        # Cell is Send (move to one fiber is fine, Rust agrees);
        # sharing it is the race, via Arc<Cell> or a Sync bound.
        expect_audit(tmp, "cell move to one fiber ok", SYNC + ASYNC + """
let runtime=AsyncRuntime();
let cell=Cell<long long>.new(0);
let a=runtime.spawn(closure once [move cell:Cell<long long>] ():void {
    cell.set(42);
    print(cell.get());
});
print(runtime.run());
""", "42\n0\n")
        expect_reject(tmp, "race: arc cell shared to fibers",
                      SYNC + ASYNC + """
let runtime=AsyncRuntime();
let shared=Arc<Cell<long long>>.new(Cell<long long>.new(0));
let a=runtime.spawn(
    closure once [move shared:Arc<Cell<long long>>] ():void {
        print(1);
    });
print(runtime.run());
""", "not Send")
        expect_reject(tmp, "race: local through channel",
                      SYNC + ASYNC + """
let ch=AsyncChannel<Local<long long>>(1);
let r=ch.send(Local<long long>.new(1));
print(r);
""", "not Send")

        expect(tmp, "top-level unsafe block unchanged",
               "extern function abs(v:int):int;\n"
               "unsafe {print(abs(-42));}\n", "42\n")

        # ---- seed divergence is labelled, not silent
        expect_reject(tmp, "seed rejects impl syntax", """
class Foo { public let v:long long;
    public constructor(v:long long){self.v=v;} }
unsafe impl Send for Foo;
print(1);
""", "", compiler=SEED)

        # ---- shipped example
        expect_audit(tmp, "examples/send_sync.nx",
                     (ROOT / "examples" / "send_sync.nx").read_text(),
                     "0\n42\n42\nalpha\nbeta\n6\n42\n")

        # Item 5 unsafe audit regressions: forged channel
        # handle of a different payload size is -EINVAL in
        # the seam (never a byte-copy overflow); RwLock
        # get copies under the guard; freeing a held seam
        # lock defers destruction until release.
        expect(tmp, "channel forged payload size", ASYNC + """
let ch=AsyncChannel<String>(1);
let forged=AsyncChannel<long long>.from_id(ch.chan_id);
print(forged.try_send(305419896));
let got=ch.try_recv();
print(got.is_ok());
print(ch.try_send(String.from("hello")));
let got2=ch.try_recv();
print(got2.is_ok());
if got2.is_ok() {let v=got2.take(); print(v.to_string());}
""", "-22\nfalse\n0\ntrue\nhello\n")
        expect(tmp, "rwlock get + lock free while held",
               SYNC + 'import "std/nx/threading.nx";\n' + """
let rw=RwLock<long long>.new(5);
rw.read_lock();
print(rw.get());
rw.read_unlock();
rw.write_lock();
rw.set(9);
print(rw.get());
rw.write_unlock();
let lock=threading_lock();
let a=lock.acquire();
print(a.is_ok());
lock.close();
let r=lock.release();
print(r.is_ok());
print(lock.acquire_nowait());
""", "5\n9\ntrue\ntrue\nfalse\n")

        # ---- TSan corpus: AtomicLong + mutex across OS threads
        src = SYNC + """
import "std/threads.nx";
static let atomic_id:int=0;
static let total:int=0;
function w(index:int):void {
    let counter=AtomicLong(atomic_id);
    for i in range(0,10000) {
        let old=counter.fetch_add(1);
        mutex_lock(0);
        total=total+1;
        mutex_unlock(0);
    }
}
let counter=atomic_long_new(0);
atomic_id=counter.id;
print(parallel_run(4,Worker(w)));
print(counter.load());
print(total);
counter.close();
"""
        p = tmp / "s.nx"; p.write_text(src)
        obj = tmp / "s.o"
        r = subprocess.run([FRONTEND, "obj", str(p), "-O2",
                            "-o", str(obj)],
                           capture_output=True, text=True, timeout=120,
                           cwd=ROOT)
        if r.returncode != 0:
            check("tsan send-sync corpus", False,
                  (r.stdout + r.stderr)[:300])
        else:
            exe3 = tmp / "s"
            r = subprocess.run(
                ["gcc", "-fsanitize=thread", "-g", "-no-pie",
                 str(obj), str(ROOT / "std" / "threads.c"),
                 str(ROOT / "std" / "host.c"),
                 str(ROOT / "std" / "nx_host.c"),
                 "-I" + str(Path.home() / "workspace" / "llvm-local"
                            / "root" / "usr" / "include"),
                 "-L" + str(Path.home() / "workspace" / "llvm-local"
                            / "root" / "usr" / "lib"
                            / "x86_64-linux-gnu"),
                 "-lssl", "-lcrypto", "-lsqlite3", "-lz", "-lbz2",
                 "-llzma", "-pthread", "-lm", "-o", str(exe3)],
                capture_output=True, text=True, timeout=180)
            if r.returncode != 0:
                skip("tsan send-sync corpus",
                     f"toolchain lacks TSan: {r.stderr[:160]}")
            else:
                q = subprocess.run([str(exe3)], capture_output=True,
                                   text=True, timeout=60)
                attempt = 0
                while (q.returncode != 0
                       and "WARNING: ThreadSanitizer" not in q.stderr
                       and attempt < 5):
                    attempt += 1
                    cmd = [str(exe3)]
                    if shutil.which("setarch"):
                        cmd = ["setarch", "x86_64", "-R", str(exe3)]
                    q = subprocess.run(cmd, capture_output=True,
                                       text=True, timeout=60)
                check("tsan send-sync corpus",
                      q.returncode == 0
                      and q.stdout == "0\n40000\n40000\n"
                      and "WARNING: ThreadSanitizer" not in q.stderr,
                      f"rc={q.returncode} out={q.stdout!r} "
                      f"err={q.stderr[:400]!r}")

    for s in skipped:
        print("SKIP", s)
    for f in failures:
        print("FAIL", f)
    if failures:
        print(f"send_sync: {len(failures)} failures of {checks} "
              f"checks ({len(skipped)} skipped)")
        return 1
    print(f"send_sync: {checks} checks passed "
          f"({len(skipped)} skipped)")
    return 0

if __name__ == "__main__":
    sys.exit(main())
