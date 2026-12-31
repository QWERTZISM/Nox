#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Item 13 tranche B group 3: std/barrier.nx (Barrier,
CountDownLatch, Semaphore) + std/typed_arena.nx
(TypedArena<T>).

Real OS-thread tests via std/thread_job.nx closure jobs
(captures are Send-checked at erasure, so a Barrier clone
moving into a thread is itself the Send proof): N parties
x M barrier phases with exact arrival/leader/phase counts
and a per-phase lower-bound arrival assertion, timeout
breaks the barrier (one timeout + one broken, aggregate
exact), abort/reset recovery, latch release and timeout
non-disturbance, semaphore permit ceiling under contention
with exact acquire/release totals. Every wait inside the
programs is bounded (wait_timeout/join timeouts) and every
subprocess run is timeout-capped, so a lost wakeup fails
instead of hanging the suite. TypedArena is differential-
tested against an exact Python slot/generation/free-list/
capacity model over seeded operations including resets,
plus move-only String values, drop-exactly-once counting
via a destructor-observable Token, stale-handle ABA after
remove and reset, and frontend guard rejections (discarded
must-use Result, move-only copy-out, !Sync arena, !Send
Rc capture). Every run is heap-audited (0 live). Blood was
not executed; clean-room Nox semantics.
"""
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
                             text=True, timeout=35)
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


SYNC_UNIT = r'''
import "std/barrier.nx";
import "std/typed_arena.nx";
let b=assert_sync<Barrier>(Barrier.new(1));
let b2=assert_send<Barrier>(b.clone());
print(b.parties(),b.phase(),b.n_waiting(),b.is_broken(),
      b.breaks(),b.strong_count());
let w1=b.wait(); let v1=w1.unwrap();
print(v1.leader,v1.phase,b.phase());
let w2=b2.wait_timeout(0); let v2=w2.unwrap();
print(v2.leader,v2.phase,b.phase(),b.n_waiting());
let bad=Barrier.try_new(0);
print(bad.is_err(),bad.unwrap_err(),sync_err_invalid());
let bad2=Barrier.try_new(-3);
print(bad2.is_err(),bad2.unwrap_err());
b.abort();
print(b.is_broken(),b.breaks());
let w3=b.wait_timeout(0);
print(w3.is_err(),w3.unwrap_err(),sync_err_broken());
b.reset();
print(b.is_broken(),b.phase(),b.n_waiting());
let w4=b.wait(); let v4=w4.unwrap();
print(v4.leader,v4.phase,b.phase());
let latch=assert_sync<CountDownLatch>(CountDownLatch.new(2));
print(latch.count(),latch.initial_count(),latch.is_open(),
      latch.try_wait(),latch.wait_timeout(20));
print(latch.count_down(),latch.count(),latch.try_wait());
print(latch.count_down_n(5),latch.count(),latch.is_open(),
      latch.count_down(),latch.count_down_n(0));
latch.wait();
print(latch.wait_timeout(0),latch.strong_count());
let bad_latch=CountDownLatch.try_new(-1);
print(bad_latch.is_err(),bad_latch.unwrap_err());
let open_latch=CountDownLatch.new(0);
print(open_latch.is_open(),open_latch.wait_timeout(0),
      open_latch.count_down());
let sem=assert_sync<Semaphore>(Semaphore.new(2));
print(sem.permits(),sem.max_permits(),sem.waiters(),
      sem.try_acquire(),sem.permits());
print(sem.acquire_timeout(20),sem.permits(),
      sem.try_acquire(),sem.acquire_timeout(20));
let r1=sem.release(); print(r1.unwrap(),sem.permits());
let r2=sem.release(); print(r2.unwrap(),sem.permits());
let r3=sem.release();
print(r3.is_err(),r3.unwrap_err(),sync_err_overflow(),
      sem.permits(),sem.total_acquired(),
      sem.total_released());
print(sem.acquire_n(2,0),sem.permits(),
      sem.acquire_n(1,20),sem.acquire_n(3,0),
      sem.acquire_n(0,0));
let r4=sem.release_n(2); print(r4.unwrap(),sem.permits());
let r5=sem.release_n(0);
print(r5.is_err(),r5.unwrap_err());
let wide=Semaphore.with_max(1,3);
let r6=wide.release(); print(r6.unwrap(),wide.permits());
let r7=wide.release(); print(r7.unwrap(),wide.permits());
let r8=wide.release();
print(r8.is_err(),r8.unwrap_err(),wide.permits());
let bad_sem=Semaphore.try_new(-1);
print(bad_sem.is_err(),bad_sem.unwrap_err());
let bad_wide=Semaphore.try_with_max(3,2);
print(bad_wide.is_err(),bad_wide.unwrap_err());
let pair=Barrier.new(2);
let w0=pair.wait_timeout(0);
print(w0.is_err(),w0.unwrap_err(),pair.is_broken(),
      pair.n_waiting());
pair.reset();
print(pair.is_broken(),pair.phase(),pair.n_waiting());
let zero_sem=Semaphore.new(0);
print(zero_sem.permits(),zero_sem.try_acquire(),
      zero_sem.acquire_timeout(20));
let arena=assert_send<TypedArena<long long>>(
    TypedArena<long long>());
print(arena.length(),arena.capacity());
'''

BARRIER_THREADS = r'''
import "std/barrier.nx";
import "std/thread_job.nx";
import "std/vector.nx";
let barrier=Barrier.new(8);
let arrivals=atomic_long_new(0);
let leaders=atomic_long_new(0);
for round in range(0,2) {
    let handles=Vector<ThreadJobHandle>();
    for t in range(0,8) {
        let b=barrier.clone();
        let job=closure once [move b:Barrier,
                copy arrivals:AtomicLong,
                copy leaders:AtomicLong,
                copy round:long long] ():long long {
            for i in range(0,200) {
                let phase=round*200+i;
                let _a=arrivals.fetch_add(1);
                let w=b.wait_timeout(10000);
                if w.is_err() {return 1000+phase;}
                let v=w.unwrap();
                if v.phase!=phase {return 2000+phase;}
                if arrivals.load()<(phase+1)*8 {
                    return 3000+phase;
                }
                if v.leader {
                    let _l=leaders.fetch_add(1);
                }
            }
            return 0;
        };
        let spawned=spawn_thread_job(job);
        if spawned.is_err() {print("spawn-err");}
        handles.push(spawned.take());
    }
    let total:long long=0;
    while handles.length()>0 {
        let h=handles.swap_remove(0);
        let rc=h.join(15000);
        if rc!=0 {total=total+8000;}
        total=total+h.result();
    }
    print("round",round,total,arrivals.load(),
          leaders.load(),barrier.phase(),
          barrier.n_waiting(),barrier.is_broken(),
          barrier.breaks());
}
arrivals.close();
leaders.close();
'''

BARRIER_BROKEN = r'''
import "std/barrier.nx";
import "std/thread_job.nx";
import "std/vector.nx";
import "std/nx/time.nx";
// Timeout breaks: 2 of 3 parties arrive, both time out
// bounded; exactly one sees timeout (1), the other
// broken (2), in either order, so the sum is exact.
let barrier=Barrier.new(3);
let handles=Vector<ThreadJobHandle>();
for t in range(0,2) {
    let b=barrier.clone();
    let job=closure once [move b:Barrier] ():long long {
        let w=b.wait_timeout(300);
        if w.is_ok() {return 900;}
        return w.unwrap_err();
    };
    let spawned=spawn_thread_job(job);
    handles.push(spawned.take());
}
let err_sum:long long=0;
while handles.length()>0 {
    let h=handles.swap_remove(0);
    let rc=h.join(10000);
    if rc!=0 {err_sum=err_sum+8000;}
    err_sum=err_sum+h.result();
}
print("timeout-break",err_sum,barrier.is_broken(),
      barrier.breaks(),barrier.n_waiting(),barrier.phase());
let late=barrier.wait_timeout(0);
print("late",late.is_err(),late.unwrap_err(),
      barrier.n_waiting());
barrier.reset();
print("reset",barrier.is_broken(),barrier.phase(),
      barrier.n_waiting());
// Recovery: full party set completes phases again.
let leaders=atomic_long_new(0);
let handles2=Vector<ThreadJobHandle>();
for t in range(0,3) {
    let b=barrier.clone();
    let job=closure once [move b:Barrier,
            copy leaders:AtomicLong] ():long long {
        for i in range(0,5) {
            let w=b.wait_timeout(10000);
            if w.is_err() {return 100+i;}
            let v=w.unwrap();
            if v.phase!=1+i {return 200+i;}
            if v.leader {let _l=leaders.fetch_add(1);}
        }
        return 0;
    };
    let spawned=spawn_thread_job(job);
    handles2.push(spawned.take());
}
let total:long long=0;
while handles2.length()>0 {
    let h=handles2.swap_remove(0);
    let rc=h.join(10000);
    if rc!=0 {total=total+8000;}
    total=total+h.result();
}
print("recovered",total,leaders.load(),barrier.phase(),
      barrier.is_broken());
leaders.close();
// Abort: 2 waiters parked (observed via n_waiting),
// main aborts, both get broken (2+2 exact).
let barrier2=Barrier.new(3);
let handles3=Vector<ThreadJobHandle>();
for t in range(0,2) {
    let b=barrier2.clone();
    let job=closure once [move b:Barrier] ():long long {
        let w=b.wait_timeout(10000);
        if w.is_ok() {return 900;}
        return w.unwrap_err();
    };
    let spawned=spawn_thread_job(job);
    handles3.push(spawned.take());
}
let parked=false;
for i in range(0,5000) {
    if barrier2.n_waiting()==2 {parked=true; break;}
    let _slept=time_sleep(0.001);
}
barrier2.abort();
let abort_sum:long long=0;
while handles3.length()>0 {
    let h=handles3.swap_remove(0);
    let rc=h.join(10000);
    if rc!=0 {abort_sum=abort_sum+8000;}
    abort_sum=abort_sum+h.result();
}
print("abort",parked,abort_sum,barrier2.is_broken(),
      barrier2.breaks(),barrier2.phase());
barrier2.reset();
print("abort-reset",barrier2.is_broken(),barrier2.phase(),
      barrier2.n_waiting());
'''

LATCH_SEM_THREADS = r'''
import "std/barrier.nx";
import "std/thread_job.nx";
import "std/vector.nx";
// Latch: 6 workers count down then wait; all released.
let latch=CountDownLatch.new(6);
let handles=Vector<ThreadJobHandle>();
for t in range(0,6) {
    let l=latch.clone();
    let job=closure once [move l:CountDownLatch]
            ():long long {
        let dropped=l.count_down();
        if !l.wait_timeout(10000) {return 100;}
        if l.count()!=0 {return 200;}
        return 0;
    };
    let spawned=spawn_thread_job(job);
    handles.push(spawned.take());
}
print("latch-main-wait",latch.wait_timeout(10000),
      latch.count(),latch.is_open());
let total:long long=0;
while handles.length()>0 {
    let h=handles.swap_remove(0);
    let rc=h.join(10000);
    if rc!=0 {total=total+8000;}
    total=total+h.result();
}
print("latch",total,latch.count_down(),latch.count());
// Latch waiters released by a later countdown; a prior
// timeout does not disturb the latch.
let latch2=CountDownLatch.new(1);
print("latch2-timeout",latch2.wait_timeout(30),
      latch2.count());
let handles2=Vector<ThreadJobHandle>();
for t in range(0,4) {
    let l=latch2.clone();
    let job=closure once [move l:CountDownLatch]
            ():long long {
        if l.wait_timeout(10000) {return 0;}
        return 100;
    };
    let spawned=spawn_thread_job(job);
    handles2.push(spawned.take());
}
print("latch2-open",latch2.count_down());
let total2:long long=0;
while handles2.length()>0 {
    let h=handles2.swap_remove(0);
    let rc=h.join(10000);
    if rc!=0 {total2=total2+8000;}
    total2=total2+h.result();
}
print("latch2",total2,latch2.is_open());
// Semaphore: 3 permits, 8 threads x 100 rounds; the
// observed concurrency ceiling must never pass 3 and
// acquire/release totals must be exact.
let sem=Semaphore.new(3);
let current=atomic_long_new(0);
let peak=atomic_long_new(0);
let handles3=Vector<ThreadJobHandle>();
for t in range(0,8) {
    let s=sem.clone();
    let job=closure once [move s:Semaphore,
            copy current:AtomicLong,
            copy peak:AtomicLong] ():long long {
        for i in range(0,100) {
            if !s.acquire_timeout(10000) {return 100;}
            let now=current.fetch_add(1)+1;
            while true {
                let seen=peak.load();
                if now<=seen {break;}
                if peak.compare_exchange(seen,now) {
                    break;
                }
            }
            let spin:long long=0;
            for j in range(0,2000) {spin=spin+j;}
            if spin<0 {return 200;}
            let _c=current.fetch_sub(1);
            let released=s.release();
            if released.is_err() {return 300;}
        }
        return 0;
    };
    let spawned=spawn_thread_job(job);
    handles3.push(spawned.take());
}
let total3:long long=0;
while handles3.length()>0 {
    let h=handles3.swap_remove(0);
    let rc=h.join(15000);
    if rc!=0 {total3=total3+8000;}
    total3=total3+h.result();
}
print("sem",total3,current.load(),peak.load()<=3,
      peak.load()>=1,sem.permits(),sem.waiters(),
      sem.total_acquired(),sem.total_released());
current.close();
peak.close();
'''

ARENA_UNIT = r'''
import "std/typed_arena.nx";
import "std/string.nx";
let a=TypedArena<long long>.with_chunk_size(4);
print(a.length(),a.is_empty(),a.capacity(),a.chunk_size(),
      a.element_size(),arena_handle_size(),a.validate(),
      a.slot_count(),a.vacant_count());
let h0=a.alloc(10); let h1=a.alloc(20); let h2=a.alloc(30);
print(h0.index,h0.generation,h1.index,h2.index,
      a.length(),a.capacity(),a.slot_count());
let g1=a.get(h1);
print(g1.unwrap(),a.contains(h0),a.get_or(h2,-1),
      a.validate_handle(h0));
let null_handle=arena_handle_null();
print(null_handle.is_null(),a.contains(null_handle),
      a.validate_handle(null_handle),arena_err_invalid(),
      a.validate_handle(ArenaHandle(99,1)),
      a.validate_handle(ArenaHandle(0,99)),
      arena_err_stale());
print(a.erase(h1),a.length(),a.vacant_count(),
      a.contains(h1),a.erase(h1));
let h3=a.alloc(99);
let g_old=a.get(h1); let g3=a.get(h3);
print(h3.index,h3.generation,g_old.is_none(),
      g3.unwrap(),a.validate(),h3.equals(h1));
let old=a.replace(h0,11); let g0=a.get(h0);
print(old.unwrap(),g0.unwrap(),h0.generation,a.length());
print(a.update(h2,31),a.get_or(h2,-1),a.update(h1,1));
let rc_old=a.replace_checked(h2,32);
print(rc_old.unwrap(),a.get_or(h2,-1));
let rc_stale=a.replace_checked(h1,1);
print(rc_stale.is_err(),rc_stale.unwrap_err());
for i in range(0,10) {let h=a.alloc(i);}
print(a.length(),a.capacity(),a.slot_count(),a.validate(),
      a.total_allocs());
a.reserve(100);
print(a.capacity(),a.validate());
a.reserve(10);
print(a.capacity());
let ks=a.keys();
print(ks.length(),ks.at(0).index,ks.at(0).generation,
      ks.at(12).index);
a.reset();
print(a.length(),a.capacity(),a.slot_count(),
      a.contains(h0),a.contains(h3),a.validate(),
      a.reset_count(),a.vacant_count());
let h4=a.alloc(7); let g4=a.get(h4);
let stale_take=a.take_checked(h0);
print(h4.index,h4.generation,g4.unwrap(),
      stale_take.is_err(),stale_take.unwrap_err());
let taken=a.take_checked(h4);
print(taken.unwrap(),a.contains(h4),a.length());
let taken2=a.take_checked(h4);
print(taken2.is_err(),taken2.unwrap_err());
let bad_chunk=TypedArena<long long>.try_with_chunk_size(0);
print(bad_chunk.is_err(),bad_chunk.unwrap_err());
let s=TypedArena<String>.with_chunk_size(2);
let k1=s.alloc(String.from("one"));
let k2=s.alloc(String.from("two"));
let k3=s.alloc(String.from("three"));
print(s.length(),s.capacity(),s.element_size(),
      s.erase(k1),s.contains(k1),s.validate());
let k4=s.alloc(String.from("uno"));
print(k4.index,k4.generation,s.contains(k1),s.validate());
let old_s=s.replace(k2,String.from("dos"));
let old_text=old_s.take();
print(old_text.to_string(),s.length());
let taken_s=s.take(k4); let taken_text=taken_s.take();
print(taken_text.to_string(),s.length(),s.contains(k4));
s.reset();
print(s.is_empty(),s.contains(k2),s.contains(k3),
      s.validate(),s.capacity());
let k5=s.alloc(String.from("fresh"));
print(k5.index,k5.generation,s.length(),s.validate());
'''

ARENA_DROP = r'''
import "std/typed_arena.nx";
static let drops:long long=0;
static let created:long long=0;
class Token {
    public let id:long long;
    public constructor(id:long long) {self.id=id;}
    destructor() {drops=drops+1;}
}
function make_token(id:long long):Token {
    created=created+1;
    return Token(id);
}
function run():long long {
    let a=TypedArena<Token>.with_chunk_size(2);
    let h0=a.alloc(make_token(1));
    let h1=a.alloc(make_token(2));
    let h2=a.alloc(make_token(3));
    print("alloc",created,drops,a.length(),a.capacity());
    print("erase",a.erase(h1),drops);
    let old=a.replace(h0,make_token(10));
    let old_token=old.take();
    print("replace",old_token.id,created,drops);
    let taken=a.take(h2);
    let token=taken.take();
    print("take",token.id,drops,a.length());
    a.reset();
    print("reset",drops,a.length(),a.contains(h0));
    let h3=a.alloc(make_token(4));
    print("realloc",h3.index,h3.generation,created,drops);
    let stale=a.replace_checked(h0,make_token(99));
    print("stale-replace",stale.is_err(),created,drops);
    return drops;
}
print("returned",run(),"created",created,"drops",drops);
'''

ARENA_DIFF = r'''
import "std/typed_arena.nx";
let a=TypedArena<long long>.with_chunk_size(4);
let history=Vector<ArenaHandle>();
let state:long long=987654321;
for op in range(0,20000) {
    state=(state*48271)%2147483647;
    let r=state%100;
    if history.length()==0 || r<35 {
        let handle=a.alloc(state);
        history.push(handle);
        print("a",handle.index,handle.generation,
              a.length(),a.capacity());
    } else {
        state=(state*48271)%2147483647;
        let handle=history.at(state%history.length());
        if r<50 {
            print("e",a.erase(handle),a.length());
        } else {
            if r<60 {
                let taken=a.take(handle);
                if taken.is_none() {
                    print("t",-1,a.length());
                } else {
                    print("t",taken.unwrap(),a.length());
                }
            } else {
                if r<70 {
                    let old=a.replace(handle,state);
                    if old.is_none() {
                        print("r",-1,a.length());
                    } else {
                        print("r",old.unwrap(),a.length());
                    }
                } else {
                    if r<80 {
                        let got=a.get(handle);
                        if got.is_none() {
                            print("g",-1,a.length());
                        } else {
                            print("g",got.unwrap(),
                                  a.length());
                        }
                    } else {
                        if r<90 {
                            print("c",a.contains(handle),
                                  a.length());
                        } else {
                            a.reserve(state%50);
                            print("s",a.capacity());
                        }
                    }
                }
            }
        }
    }
    if op%4000==3999 {
        a.reset();
        print("x",a.length(),a.capacity(),a.slot_count(),
              a.validate(),a.vacant_count());
    }
}
print("v",a.validate(),a.slot_count(),a.vacant_count(),
      a.capacity(),a.length());
let ks=a.keys();
for i in range(0,ks.length()) {
    print("k",ks.at(i).index,ks.at(i).generation,
          a.get_or(ks.at(i),-1));
}
'''


def arena_diff_expected():
    chunk = 4
    state = 987654321
    generations = []
    alive = {}
    free = []
    capacity = 0
    history = []
    out = []

    def live(handle):
        slot, gen = handle
        return (0 <= slot < len(generations)
                and generations[slot] == gen
                and slot in alive)

    def finish_remove(slot):
        del alive[slot]
        generations[slot] += 1
        free.append(slot)

    for op in range(20000):
        state = state * 48271 % 2147483647
        r = state % 100
        if not history or r < 35:
            if free:
                slot = free.pop()
            else:
                slot = len(generations)
                if slot >= capacity:
                    capacity += chunk
                generations.append(1)
            alive[slot] = state
            history.append((slot, generations[slot]))
            out.append(f"a {slot} {generations[slot]} "
                       f"{len(alive)} {capacity}")
        else:
            state = state * 48271 % 2147483647
            handle = history[state % len(history)]
            slot = handle[0]
            if r < 50:
                if live(handle):
                    finish_remove(slot)
                    out.append(f"e true {len(alive)}")
                else:
                    out.append(f"e false {len(alive)}")
            elif r < 60:
                if live(handle):
                    value = alive[slot]
                    finish_remove(slot)
                    out.append(f"t {value} {len(alive)}")
                else:
                    out.append(f"t -1 {len(alive)}")
            elif r < 70:
                if live(handle):
                    old = alive[slot]
                    alive[slot] = state
                    out.append(f"r {old} {len(alive)}")
                else:
                    out.append(f"r -1 {len(alive)}")
            elif r < 80:
                value = alive[slot] if live(handle) else -1
                out.append(f"g {value} {len(alive)}")
            elif r < 90:
                out.append(
                    f"c {str(live(handle)).lower()} {len(alive)}")
            else:
                entries = state % 50
                if entries > 0:
                    target = ((entries + chunk - 1) // chunk
                              * chunk)
                    capacity = max(capacity, target)
                out.append(f"s {capacity}")
        if op % 4000 == 3999:
            alive.clear()
            generations = [g + 1 for g in generations]
            free = list(reversed(range(len(generations))))
            out.append(f"x 0 {capacity} {len(generations)} "
                       f"true {len(free)}")
    out.append(f"v true {len(generations)} {len(free)} "
               f"{capacity} {len(alive)}")
    for slot in sorted(alive):
        out.append(f"k {slot} {generations[slot]} {alive[slot]}")
    return "\n".join(out) + "\n"


def main():
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        shutil.copytree(ROOT / "std", root / "std",
                        ignore=shutil.ignore_patterns("*.o"))
        h = Harness(root)

        h.expect_lines("sync-unit", SYNC_UNIT, "\n".join([
            "1 0 0 false 0 2",
            "true 0 1",
            "true 1 2 0",
            "true 3 3",
            "true 3",
            "true 1",
            "true 2 2",
            "false 3 0",
            "true 3 4",
            "2 2 false false false",
            "true 1 false",
            "1 0 true false 0",
            "true 1",
            "true 3",
            "true true false",
            "2 2 0 true 1",
            "true 0 false false",
            "1 1",
            "2 2",
            "true 4 4 2 2 2",
            "true 0 false false false",
            "2 2",
            "true 3",
            "2 2",
            "3 3",
            "true 4 3",
            "true 3",
            "true 3",
            "true 1 true 1",
            "false 1 0",
            "0 false false",
            "0 0",
        ]) + "\n")

        h.expect_lines("barrier-threads", BARRIER_THREADS,
                       "round 0 0 1600 200 200 0 false 0\n"
                       "round 1 0 3200 400 400 0 false 0\n")
        # Second run at -O0: same exact counts.
        h.expect_lines("barrier-threads-O0", BARRIER_THREADS,
                       "round 0 0 1600 200 200 0 false 0\n"
                       "round 1 0 3200 400 400 0 false 0\n",
                       opt="-O0")

        h.expect_lines("barrier-broken", BARRIER_BROKEN,
                       "\n".join([
                           "timeout-break 3 true 1 2 0",
                           "late true 2 2",
                           "reset false 1 0",
                           "recovered 0 5 6 false",
                           "abort true 4 true 1 0",
                           "abort-reset false 1 0",
                       ]) + "\n")

        h.expect_lines("latch-sem-threads",
                       LATCH_SEM_THREADS, "\n".join([
                           "latch-main-wait true 0 true",
                           "latch 0 false 0",
                           "latch2-timeout false 1",
                           "latch2-open true",
                           "latch2 0 true",
                           "sem 0 0 true true 3 0 800 800",
                       ]) + "\n")

        h.expect_lines("arena-unit", ARENA_UNIT, "\n".join([
            "0 true 0 4 8 16 true 0 0",
            "0 1 1 2 3 4 3",
            "20 true 30 0",
            "true false 2 2 2 1 1",
            "true 2 1 false false",
            "1 2 true 99 true false",
            "10 11 1 3",
            "true 31 false",
            "31 32",
            "true 1",
            "13 16 13 true 14",
            "100 true",
            "100",
            "13 0 1 12",
            "0 100 13 false false true 1 13",
            "0 2 7 true 1",
            "7 false 0",
            "true 1",
            "true 2",
            "3 4 24 true false true",
            "0 2 false true",
            "two 3",
            "uno 2 false",
            "true false false true 4",
            "0 4 1 true",
        ]) + "\n")

        # Drop-exactly-once: 6 Tokens created (incl. the
        # stale-replace value destroyed on Err), 6 drops
        # by the time run() returns and its locals die.
        h.expect_lines("arena-drop", ARENA_DROP, "\n".join([
            "alloc 3 0 3 4",
            "erase true 1",
            "replace 1 4 1",
            "take 3 1 1",
            "reset 2 0 false",
            "realloc 0 2 5 2",
            "stale-replace true 6 3",
            "returned 3 created 6 drops 6",
        ]) + "\n")

        expected = arena_diff_expected()
        for opt in ("-O0", "-O2"):
            out = h.run_ok(f"arena-diff{opt}", ARENA_DIFF, opt)
            check(f"arena-diff{opt} oracle", out == expected,
                  "first divergence: " + next(
                      (f"{a!r} != {b!r}" for a, b in zip(
                          out.splitlines(),
                          expected.splitlines()) if a != b),
                      f"line counts {len(out.splitlines())} vs "
                      f"{len(expected.splitlines())}"))

        # Hello size guard: new std modules must not change
        # the freestanding hello binary (6120 bytes).
        built = h.build('print("hello");\n')
        check("hello build", built.returncode == 0,
              built.stdout + built.stderr)
        if built.returncode == 0:
            size = h.exe.stat().st_size
            check("hello size 6120", size == 6120, str(size))

        # Frontend guards: discarded must-use Results,
        # move-only copy-out, !Sync arena, !Send capture.
        h.expect_reject(
            "reject discarded barrier wait",
            'import "std/barrier.nx";\n'
            'let b=Barrier.new(1);\nb.wait();\nprint(1);\n',
            "must")
        h.expect_reject(
            "reject discarded semaphore release",
            'import "std/barrier.nx";\n'
            'let s=Semaphore.new(1);\ns.release();\n'
            'print(1);\n',
            "must")
        h.expect_reject(
            "reject discarded take_checked",
            'import "std/typed_arena.nx";\n'
            'let a=TypedArena<long long>();\n'
            'let k=a.alloc(1);\na.take_checked(k);\n'
            'print(1);\n',
            "must")
        h.expect_reject(
            "reject arena get move-only",
            'import "std/typed_arena.nx";\n'
            'import "std/string.nx";\n'
            'let a=TypedArena<String>();\n'
            'let k=a.alloc(String.from("x"));\n'
            'let g=a.get(k);\nprint(g.is_some());\n',
            "copies a move-only")
        h.expect_reject(
            "reject arena remove move-only",
            'import "std/typed_arena.nx";\n'
            'import "std/string.nx";\n'
            'let a=TypedArena<String>();\n'
            'let k=a.alloc(String.from("x"));\n'
            'print(a.remove(k));\n',
            "copies a move-only")
        h.expect_reject(
            "reject arena get_or move-only",
            'import "std/typed_arena.nx";\n'
            'import "std/string.nx";\n'
            'let a=TypedArena<String>();\n'
            'let k=a.alloc(String.from("x"));\n'
            'let g=a.get_or(k,String.from("y"));\n'
            'print(g.length());\n',
            "copies a move-only")
        h.expect_reject(
            "reject arena sync",
            'import "std/barrier.nx";\n'
            'import "std/typed_arena.nx";\n'
            'let a=TypedArena<long long>();\n'
            'let s=assert_sync<TypedArena<long long>>'
            '(move a);\nprint(s.length());\n',
            "not Sync")
        h.expect_reject(
            "reject arena send rc payload",
            'import "std/barrier.nx";\n'
            'import "std/typed_arena.nx";\n'
            'let a=TypedArena<Rc<long long>>();\n'
            'let s=assert_send<TypedArena<Rc<long long>>>'
            '(move a);\nprint(s.length());\n',
            "not Send")
        h.expect_reject(
            "reject rc capture into thread job",
            'import "std/barrier.nx";\n'
            'import "std/thread_job.nx";\n'
            'let rc=Rc<long long>.new(3);\n'
            'let job=closure once [move rc:Rc<long long>] '
            '():long long {return rc.get();};\n'
            'let spawned=spawn_thread_job(job);\n'
            'print(spawned.is_ok());\n',
            "not Send")

    print(f"item13b_sync_arena: {checks} checks, "
          f"{len(failures)} failures")
    if failures:
        for failure in failures:
            print("FAIL", failure)
        return 1
    print("item13b_sync_arena: PASS")
    return 0


if __name__ == "__main__":
    sys.exit(main())
