#!/usr/bin/env python3
"""P1 item 4: allocator failure, pointer escape, race/thread audit and
move-only collections.

Allocator: fault injection via the audit runtime's NIX_HEAP_FAIL_AT
(the nth allocation returns NULL like a real allocator; the program
must panic definedly, exit 101, never dereference null or double-free)
and via a --custom-allocator C harness failing the nth allocation.
Pointer escape: adversarial rejects/accepts around exposure.
Threads: atomics orderings, mutex, parallel_run join/shutdown edges,
--strict-threads race rejects, TSan/ASan when the toolchain has them
(explicit SKIP otherwise, never counted).
Move-only: Vector/Option/HashMap with destructor elements; transfer,
growth, removal, clear and destruction exactly once, proven by
destructor-counter output order plus heap audit zero live blocks.
"""
import os, shutil, signal, subprocess, sys, tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
FRONTEND = str(ROOT / "nxc-self")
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

TICKET = ('class Ticket { public let id:int; '
          'public constructor(n:int){self.id=n;} '
          'destructor(){print(self.id);} }\n')

def build(tmp, src, opt="-O2", audit=True, extra=(), compiler=FRONTEND):
    p = tmp / "t.nx"; p.write_text(src)
    exe = tmp / "t"
    if exe.exists(): exe.unlink()
    args = [compiler, "build", str(p), opt, *extra, "-o", str(exe)]
    if audit: args.insert(4, "--audit-heap")
    r = subprocess.run(args, capture_output=True, text=True, timeout=60, cwd=ROOT)
    return r, exe

def expect_out(tmp, name, src, expected, opt="-O2", extra=()):
    r, exe = build(tmp, src, opt=opt, extra=extra)
    if r.returncode != 0:
        check(name, False, f"build rejected: {(r.stdout + r.stderr)[:300]}")
        return
    q = subprocess.run([str(exe)], capture_output=True, text=True, timeout=30)
    ok = (q.returncode == 0 and q.stdout == expected
          and ("live blocks" not in q.stderr
               or "0 live blocks, 0 live bytes" in q.stderr))
    check(name, ok, f"rc={q.returncode} out={q.stdout!r} err={q.stderr[:200]!r}")

def expect_reject(tmp, name, src, needle="", extra=()):
    r, _ = build(tmp, src, audit=False, extra=extra)
    ok = r.returncode != 0 and needle in (r.stdout + r.stderr)
    check(name, ok, f"rc={r.returncode} out={(r.stdout + r.stderr)[:300]!r}")

def expect_signal(tmp, name, src, sig, extra=()):
    r, exe = build(tmp, src, extra=extra)
    if r.returncode != 0:
        check(name, False, f"build rejected: {(r.stdout + r.stderr)[:300]}")
        return
    q = subprocess.run([str(exe)], capture_output=True, text=True, timeout=30)
    check(name, q.returncode == (sig if sig > 64 else -sig), f"rc={q.returncode} out={q.stdout!r}")

def main():
    with tempfile.TemporaryDirectory() as d:
        tmp = Path(d)
        shutil.copytree(ROOT / "std", tmp / "std",
                        ignore=shutil.ignore_patterns("*.o"))

        # ---- move-only collections: exactly-once destruction ----
        vec = 'import "std/vector.nx";\n' + TICKET
        main_prog = vec + """
function take(t:Ticket):void { print(t.id); }
let a=Ticket(1); take(move a);
let v=Vector<Ticket>();
for i in range(0,20) { v.push(Ticket((int)i)); }
print(v.length());
let p=v.pop(); print(p.id);
let s=v.swap_remove(0); print(s.id);
let r=v.remove(0); print(r.id);
v.set(0,Ticket(100));
v.reverse();
v.clear();
print(v.length());
"""
        # take prints+destructs 1; pop 19, swap_remove 0, remove 18,
        # set destroys 1, clear destroys reverse order 100,2..17,
        # scope exit destructs r,s,p = 18,0,19. Every id exactly once
        # as a destructor (plus the explicit id prints).
        expected = ("1\n1\n20\n19\n0\n18\n1\n100\n"
                    + "".join(f"{i}\n" for i in range(2, 18))
                    + "0\n18\n0\n19\n")
        for opt in ("-O0", "-O2"):
            expect_out(tmp, f"moveonly-vector{opt}", main_prog, expected, opt=opt)

        expect_out(tmp, "moveonly-nested", vec + """
let outer=Vector<Vector<Ticket>>();
for i in range(0,5) {
    let inner=Vector<Ticket>();
    inner.push(Ticket((int)i));
    inner.push(Ticket((int)i+10));
    outer.push(move inner);
}
let got=outer.pop();
let t=got.pop(); print(t.id);
outer.clear();
print(outer.length());
""", "14\n" + "".join(f"{i}\n" for i in (13, 3, 12, 2, 11, 1, 10, 0))
     + "0\n14\n4\n")

        expect_out(tmp, "moveonly-hashmap-option",
                   'import "std/hashmap.nx";\n' + TICKET + """
let m=HashMap<string,Ticket>();
m.put("x",Ticket(7));
m.put("x",Ticket(8));
m.put("y",Ticket(9));
let t=m.take("x"); let tv=t.take(); print(tv.id);
print(m.length());
let missing=m.take("z"); print(missing.is_none());
m.clear();
let o=some<Ticket>(Ticket(11));
let ov=o.take(); print(ov.id);
print(o.is_none());
let e=none<Ticket>(); print(e.is_none());
""", "7\n8\n1\ntrue\n9\n11\ntrue\ntrue\n11\n8\n")

        expect_out(tmp, "moveonly-growth-reserve", vec + """
let v=Vector<Ticket>();
v.reserve(64);
for i in range(0,50) { v.push(Ticket((int)i)); }
print(v.length());
drop(v);
print(99);
""", "50\n" + "".join(f"{i}\n" for i in range(49, -1, -1)) + "99\n")

        expect_out(tmp, "moveonly-param-forward", vec + """
function wrap(t:Ticket):Vector<Ticket> {
    let v=Vector<Ticket>(); v.push(move t); return move v;
}
let v=wrap(Ticket(5));
let t=v.pop(); print(t.id);
""", "5\n5\n")

        # ---- move-only rejects: no copy-out, no use-after-move ----
        expect_reject(tmp, "copy-push", vec +
                      "let v=Vector<Ticket>();let t=Ticket(1);v.push(t);",
                      "move-only")
        expect_reject(tmp, "use-after-move-arg", vec +
                      "function take(t:Ticket):void{print(t.id);}"
                      "let t=Ticket(1);take(move t);print(t.id);")
        expect_reject(tmp, "copy-at", vec +
                      "let v=Vector<Ticket>();v.push(Ticket(1));"
                      "let t=v.at(0);print(t.id);", "copies a move-only")
        expect_reject(tmp, "copy-get", vec +
                      "let v=Vector<Ticket>();v.push(Ticket(1));"
                      "let o=v.get(0);print(o.is_some());", "copies a move-only")
        expect_reject(tmp, "copy-unwrap", vec +
                      "let o=some<Ticket>(Ticket(1));"
                      "let t=o.unwrap();print(t.id);", "copies a move-only")
        expect_reject(tmp, "hashmap-remove-discard",
                      'import "std/hashmap.nx";\n' + TICKET +
                      'let m=HashMap<string,Ticket>();m.put("x",Ticket(1));'
                      'print(m.remove("x"));', "copies a move-only")
        expect_reject(tmp, "hashmap-get-copy",
                      'import "std/hashmap.nx";\n' + TICKET +
                      'let m=HashMap<string,Ticket>();m.put("x",Ticket(1));'
                      'let o=m.get("x");print(o.is_some());',
                      "copies a move-only")
        expect_reject(tmp, "self-push", vec +
                      "let v=Vector<Ticket>();v.push(move v);")
        expect_reject(tmp, "discard-pop", vec +
                      "let v=Vector<Ticket>();v.push(Ticket(1));v.pop();")
        expect_reject(tmp, "move-one-arm", vec +
                      "function take(t:Ticket):void{print(t.id);}"
                      "let t=Ticket(1);if true {take(move t);}print(t.id);")
        expect_reject(tmp, "storage-get-user-class", TICKET + """
class Box { private storage:Ticket;
    public constructor(){self.storage=empty_storage();}
    public function put(t:Ticket):void{storage_push(move t);}
    public const function peek():Ticket{return storage_get(0);} }
let b=Box();b.put(Ticket(1));let t=b.peek();print(t.id);
""", "storage_get copies")

        # ---- allocator failure: fault injection traps definedly ----
        alloc_prog = """
import "std/hashmap.nx";
let v=Vector<int>();
for i in range(0,100) { v.push((int)i); }
v.reserve(1000);
let s=concat("hello ","world");
let m=HashMap<string,int>(); m.put("x",42);
let a:int[]=alloc(10); a[0]=7;
let b=hashmap(16); map_put(b,1,2);
print(v.at(99)+m.get_or("x",0)+a[0]);print(map_get(b,1,0));
print(s);
"""
        r, exe = build(tmp, alloc_prog)
        check("alloc-baseline-build", r.returncode == 0,
              (r.stdout + r.stderr)[:300])
        if r.returncode == 0:
            q = subprocess.run([str(exe)], capture_output=True, text=True,
                               timeout=30)
            check("alloc-baseline", q.returncode == 0
                  and "0 live blocks" in q.stderr, q.stderr[:200])
            traps = 0
            for n in range(1, 40):
                env = dict(os.environ, NIX_HEAP_FAIL_AT=str(n))
                q = subprocess.run([str(exe)], capture_output=True, text=True,
                                   timeout=30, env=env)
                if q.returncode == 0:
                    check(f"alloc-fail-{n}-beyond", "0 live blocks" in q.stderr,
                          q.stderr[:200])
                    break
                # Defined failure: panic, no audit abort, no partial output
                # beyond what completed before the failing allocation.
                check(f"alloc-fail-{n}", q.returncode == 101,
                      f"rc={q.returncode} err={q.stderr[:200]!r}")
                traps += 1
            check("alloc-fail-covered", traps >= 5, f"only {traps} sites")

        # Custom-allocator harness: nth allocation fails, both compilers.
        harness = tmp / "harness.c"
        harness.write_text("""
#include <stddef.h>
#include <stdlib.h>
static int budget = -1;
static int fail_next(void) {
    if (budget < 0) { const char *s = getenv("FAIL_AT");
        budget = s ? atoi(s) : 0; }
    return budget && --budget == 0;
}
void *nix_rt_calloc(size_t n, size_t w) {
    if (fail_next()) return NULL;
    return calloc(n, w);
}
void *nix_rt_realloc(void *p, size_t n) {
    if (fail_next()) return NULL;
    return realloc(p, n);
}
void nix_rt_free(void *p) { free(p); }
extern int SAMPLE(void);
int main(void) { return SAMPLE() != 42; }
""")
        for name, compiler in (("frontend", FRONTEND), ("seed", SEED)):
            src = tmp / "c.nx"
            src.write_text("function sample():int{"
                           "let a:int[]=alloc(4);a[0]=40;"
                           "let b:int[]=vector(1);push(b,2);"
                           "return a[0]+b[0];}\n")
            obj = tmp / "c.o"
            if obj.exists(): obj.unlink()
            r = subprocess.run([compiler, "obj", str(src), "--lib",
                                "--custom-allocator", "-O2", "-o", str(obj)],
                               capture_output=True, text=True, timeout=60,
                               cwd=ROOT)
            check(f"custom-alloc-{name}-obj", r.returncode == 0,
                  (r.stdout + r.stderr)[:300])
            if r.returncode != 0:
                continue
            exe2 = tmp / "c"
            sym = "nx_sample" if name == "seed" else "mini_sample"
            r = subprocess.run(["cc", "-O2", "-DSAMPLE=" + sym, str(obj),
                                str(harness), "-lm", "-o", str(exe2)],
                               capture_output=True, text=True, timeout=60)
            check(f"custom-alloc-{name}-link", r.returncode == 0,
                  r.stderr[:300])
            if r.returncode != 0:
                continue
            for n, want in ((0, 0), (1, 101), (2, 101)):
                env = dict(os.environ, FAIL_AT=str(n))
                q = subprocess.run([str(exe2)], capture_output=True,
                                   text=True, timeout=30, env=env)
                check(f"custom-alloc-{name}-fail{n}", q.returncode == want,
                      f"rc={q.returncode} out={q.stdout!r}")

        # ---- pointer escape audit ----
        expect_reject(tmp, "escape-return-ptr",
                      "function f():int{let a:int[]=alloc(1);"
                      "unsafe{let p=&a[0];return p;}}print(f());")
        expect_reject(tmp, "escape-borrow-after-addr",
                      "let a:int[]=alloc(1);unsafe{let p=&a[0];*p=1;}"
                      "borrow a as v{print(v[0]);}", "exposed")
        expect_reject(tmp, "escape-move-after-addr",
                      "let a:int[]=alloc(1);unsafe{let p=&a[0];*p=1;}"
                      "let b=move a;print(b[0]);", "move after taking address")
        expect_reject(tmp, "escape-drop-after-addr",
                      "let a:int[]=alloc(1);unsafe{let p=&a[0];*p=1;}drop(a);",
                      "drop after taking address")
        expect_reject(tmp, "escape-loop-borrow",
                      "let a:int[]=alloc(1);for i in range(0,2){"
                      "borrow a as v{print(v[0]);}"
                      "unsafe{let p=&a[0];*p=42;}continue;}",
                      "loop header")
        expect_reject(tmp, "escape-defer-drop",
                      "function f():void{let a:int[]=alloc(1);a[0]=42;"
                      "unsafe{let p=&a[0];defer print(*p);}drop(a);}f();",
                      "drop after taking address")
        expect_out(tmp, "escape-scoped-ok",
                   "let a:int[]=alloc(1);unsafe scoped{let p=&a[0];*p=42;}"
                   "borrow a as v{print(v[0]);}", "42\n")
        expect_out(tmp, "escape-defer-scoped-ok",
                   "function f():void{let a:int[]=alloc(1);a[0]=42;"
                   "unsafe scoped{let p=&a[0];defer print(*p);}drop(a);}f();",
                   "42\n")
        expect_signal(tmp, "escape-ptr-offset-oob",
                      "let a:int[]=alloc(2);unsafe{let p=&a[0];"
                      "let q=ptr_offset(p,100);print(*q);}", 101)
        expect_signal(tmp, "escape-text-understate",
                      'let s="hi";print(text_byte(s,5,2));', 101)
        expect_reject(tmp, "escape-text-reserved",
                      "function text_byte(s:string,i:int,n:int):int"
                      "{return 0;}print(1);", "reserved")

        # ---- threads / races ----
        threads = 'import "std/threads.nx";\n'
        expect_out(tmp, "thread-mutex-counter", threads + """
static let total:int=0;
function w(index:int):void {
    for i in range(0,10000) {
        mutex_lock(0); total=total+1; mutex_unlock(0);
    }
}
print(parallel_run(4,Worker(w)));
print(total);
""", "0\n40000\n")
        expect_out(tmp, "thread-atomic-counter", threads + """
static let total:uint32_t=0;
function w(index:int):void {
    for i in range(0,10000) {
        unsafe { let p=&total; let old=atomic_fetch_add(p,1,acq_rel); }
    }
}
print(parallel_run(4,Worker(w)));
unsafe { let p=&total; print(atomic_load(p,seq_cst)); }
""", "0\n40000\n")
        expect_out(tmp, "atomic-orderings", """
let s:uint32_t=0;
unsafe {
    let p=&s;
    atomic_store(p,40,release);
    print(atomic_fetch_add(p,2,acq_rel));
    print(atomic_load(p,acquire));
    print(atomic_compare_exchange(p,42,7,seq_cst));
    print(atomic_exchange(p,0,relaxed));
    atomic_fence(seq_cst);
    print(atomic_load(p,relaxed));
}
""", "40\n42\ntrue\n7\n0\n")
        expect_reject(tmp, "atomic-bad-order",
                      "let s:uint32_t=0;unsafe{let p=&s;"
                      "atomic_store(p,1,acquire);}", "invalid memory order")
        expect_out(tmp, "parallel-invalid-count", threads + """
function w(index:int):void { print(index); }
print(parallel_run(0,Worker(w)));
print(parallel_run(-1,Worker(w)));
print(parallel_run(1000,Worker(w)));
""", "22\n22\n22\n")
        expect_signal(tmp, "mutex-bad-slot", threads + "mutex_lock(64);",
                      signal.SIGABRT)
        expect_signal(tmp, "mutex-double-unlock", threads + "mutex_unlock(0);",
                      signal.SIGABRT)
        expect_signal(tmp, "mutex-relock", threads +
                      "mutex_lock(0);mutex_lock(0);", signal.SIGABRT)
        expect_reject(tmp, "strict-threads-race", threads + """
static let total:int=0;
function w(index:int):void { total=total+1; }
print(parallel_run(4,Worker(w)));
""", "shared mutable", extra=("--strict-threads",))
        expect_out(tmp, "thread-local-ok", threads + """
thread_local let visits:int=0;
function w(index:int):void { visits=visits+1; }
print(parallel_run(4,Worker(w)));
print(visits);
""", "0\n0\n", extra=("--strict-threads",))

        # ---- sanitizers on emitted code, when available ----
        def sanitizer(name, flag, src, extra_c=()):
            p = tmp / "s.nx"; p.write_text(src)
            obj = tmp / "s.o"
            if obj.exists(): obj.unlink()
            r = subprocess.run([FRONTEND, "obj", str(p), "-O2",
                                "-o", str(obj)],
                               capture_output=True, text=True, timeout=60,
                               cwd=ROOT)
            if r.returncode != 0:
                check(name, False, (r.stdout + r.stderr)[:300]); return
            exe3 = tmp / "s"
            # gcc's TSan runtime works on this kernel; clang 23's
            # aborts on an unexpected memory mapping before main.
            cc = "gcc" if "thread" in flag else "cc"
            pie = ["-no-pie"] if "thread" in flag else []
            r = subprocess.run([cc, flag, "-g", *pie, str(obj), *extra_c,
                                "-pthread", "-lm", "-o", str(exe3)],
                               capture_output=True, text=True, timeout=120)
            if r.returncode != 0:
                skip(name, f"toolchain lacks {flag}: {r.stderr[:120]}")
                return
            q = subprocess.run([str(exe3)], capture_output=True, text=True,
                               timeout=60)
            # 0.74: TSan shadow-mapping abort is ASLR-dependent and
            # happens before main with no TSan warning; retry under
            # setarch -R (ADDR_NO_RANDOMIZE). A real race report
            # ("WARNING: ThreadSanitizer") is never retried away.
            attempt = 0
            while ("thread" in flag and q.returncode != 0
                   and "WARNING: ThreadSanitizer" not in q.stderr
                   and ("unexpected memory mapping" in q.stderr
                        or "ThreadSanitizer" in q.stderr
                        or (q.returncode in (-11, -6)
                            and not q.stderr))
                   and attempt < 5):
                attempt += 1
                cmd = [str(exe3)]
                import shutil as _sh
                if _sh.which("setarch"):
                    cmd = ["setarch", "x86_64", "-R", str(exe3)]
                q = subprocess.run(cmd, capture_output=True, text=True,
                                   timeout=60)
            bad = ("ERROR: AddressSanitizer" in q.stderr
                   or "WARNING: ThreadSanitizer" in q.stderr
                   or "runtime error:" in q.stderr)
            check(name, q.returncode == 0 and not bad,
                  f"rc={q.returncode} err={q.stderr[:400]!r}")

        sanitizer("asan-moveonly", "-fsanitize=address,undefined", vec + """
let v=Vector<Ticket>();
for i in range(0,30) { v.push(Ticket((int)i)); }
let p=v.pop(); print(p.id);
let s=v.swap_remove(3); print(s.id);
let r=v.remove(3); print(r.id);
v.set(0,Ticket(100));
v.clear();
""")
        sanitizer("tsan-threads", "-fsanitize=thread", threads + """
static let total:int=0;
function w(index:int):void {
    for i in range(0,2000) {
        mutex_lock(0); total=total+1; mutex_unlock(0);
    }
}
print(parallel_run(4,Worker(w)));
print(total);
""", extra_c=(str(ROOT / "std" / "threads.c"),))

    for s in skipped:
        print("SKIP", s)
    for f in failures:
        print("FAIL", f)
    if failures:
        print(f"alloc_race: {len(failures)} failures of {checks} checks"
              f" ({len(skipped)} skipped)")
        return 1
    print(f"alloc_race: {checks} checks passed ({len(skipped)} skipped)")
    return 0

if __name__ == "__main__":
    sys.exit(main())
