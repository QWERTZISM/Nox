#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Item 14 group A: std/task_scope.nx structured
concurrency (TaskScope/fork, all/race/race_ok/
with_timeout/par_map, typed CancelToken, linear-ish
Task<T>) over the existing fiber scheduler.

Deterministic where possible: one worker, preemption
off, yield-count jobs for race ordering, distinct
sleeps elsewhere; real scheduler live-task counts
asserted back to baseline (1 = the main task) after
every combinator, cancellation side-effect counters
asserted stopped, defer/Ticket-destructor cleanup
counts exact. Negative controls: child error
propagation, race_ok all-fail, empty all/race/race_ok,
fork-after-wait, par_map bad limit, non-Send capture
and non-Send payload compile rejections, borrow
capture rejection, discarded must-use Result
rejection, double-join panic (101), child panic kills
the process (101, named task, S0.6). Every successful
run is heap-audited (0 live). Blood was not executed;
clean-room Nox semantics, cooperative cancellation.
"""
import resource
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
    """Sources live in ROOT (std imports resolve
    relative to the source file); exes in a temp dir."""

    def __init__(self, tmp):
        self.tmp = tmp
        self.n = 0

    def build(self, code, opt="-O2"):
        self.n += 1
        src = ROOT / f".item14-scope-{self.n}.nx"
        exe = self.tmp / f"app{self.n}"
        src.write_text(code)
        try:
            built = subprocess.run(
                [DRIVER, "build", str(src), opt,
                 "--audit-heap", "-o", str(exe)],
                capture_output=True, text=True, timeout=180,
                cwd=ROOT)
        finally:
            src.unlink(missing_ok=True)
        return built, exe

    def run_ok(self, name, code, opt="-O2"):
        built, exe = self.build(code, opt)
        check(name + " build", built.returncode == 0,
              (built.stdout + built.stderr)[:600])
        if built.returncode != 0:
            return ""
        ran = subprocess.run([str(exe)], capture_output=True,
                             text=True, timeout=60, cwd=ROOT)
        check(name + " exit", ran.returncode == 0,
              f"rc={ran.returncode} {ran.stderr[:400]}")
        check(name + " heap", "0 live blocks, 0 live bytes"
              in ran.stderr, ran.stderr[:400])
        return ran.stdout

    def expect(self, name, code, expected, opt="-O2"):
        out = self.run_ok(name, code, opt)
        check(name + " output", out == expected,
              f"got:\n{out}\nwant:\n{expected}")

    def expect_panic(self, name, code, needle):
        built, exe = self.build(code)
        check(name + " build", built.returncode == 0,
              (built.stdout + built.stderr)[:600])
        if built.returncode != 0:
            return
        ran = subprocess.run([str(exe)], capture_output=True,
                             text=True, timeout=60, cwd=ROOT)
        check(name + " exit 101", ran.returncode == 101,
              f"rc={ran.returncode} out={ran.stdout[:200]} "
              f"err={ran.stderr[:300]}")
        check(name + " message", needle in ran.stderr,
              ran.stderr[:400])
        check(name + " no unreachable",
              "unreachable" not in ran.stdout, ran.stdout[:200])

    def expect_reject(self, name, code, needle):
        built, _exe = self.build(code)
        check(name + " rejected", built.returncode != 0,
              "build unexpectedly succeeded")
        check(name + " diagnostic",
              needle in (built.stdout + built.stderr),
              (built.stdout + built.stderr)[:500])


HEAD = r'''
import "std/task_scope.nx";
import "std/sync.nx";
closure once send ScopeJobString(tok:CancelToken)
    :Result<String,long long>;
class Ticket {
    public let id:long long;
    public let drops:AtomicLong;
    public constructor(id:long long,drops:AtomicLong) {
        self.id=id; self.drops=drops;
    }
    destructor() { let old=self.drops.fetch_add(1); }
}
function bump(counter:AtomicLong):void {
    let old=counter.fetch_add(1);
}
function scope_destructor_probe(runtime:AsyncRuntime,
        report:AtomicLong):long long {
    let scope=TaskScope.new(runtime);
    let task=scope.fork<long long,ScopeJobLL>(
        closure once [copy report:AtomicLong]
        (tok:CancelToken):Result<long long,long long> {
        let rc=tok.sleep_ms(5000);
        let old=report.fetch_add((long long)rc);
        return Result<long long,long long>.err(
            tok.check());
    });
    let rc=async_yield();
    // Neither task.join() nor scope.wait(): Task drop
    // and scope destruction cancel+join (task first,
    // at this return; scope right after).
    return 7;
}
'''

MAIN = HEAD + r'''
let _pre=async_set_preemption(false,10);
let _workers=async_set_workers(1);
let runtime=AsyncRuntime();
let main_task=runtime.spawn_result(
    closure once [copy runtime:AsyncRuntime]():long long {
    print("baseline",async_live_tasks());
    // --- all: values in fork order ---
    let scope=TaskScope.new(runtime);
    let tasks=Vector<Task<long long>>();
    tasks.push(scope.fork<long long,ScopeJobLL>(
        closure once (tok:CancelToken)
        :Result<long long,long long> {
        let rc=tok.sleep_ms(30);
        return Result<long long,long long>.ok(1);
    }));
    tasks.push(scope.fork<long long,ScopeJobLL>(
        closure once (tok:CancelToken)
        :Result<long long,long long> {
        return Result<long long,long long>.ok(2);
    }));
    tasks.push(scope.fork<long long,ScopeJobLL>(
        closure once (tok:CancelToken)
        :Result<long long,long long> {
        let rc=tok.sleep_ms(10);
        return Result<long long,long long>.ok(3);
    }));
    let all=task_all<long long>(move tasks);
    let vals=all.take();
    print("all",vals.at(0),vals.at(1),vals.at(2),
          async_live_tasks());
    scope.wait();
    // fork after wait: failed task, job dropped unrun,
    // capture cleaned up exactly once.
    let drops=atomic_long_new(0);
    let bodies=atomic_long_new(0);
    let ticket=Ticket(1,drops);
    let late=scope.fork<long long,ScopeJobLL>(
        closure once [move ticket:Ticket,
                      copy bodies:AtomicLong]
        (tok:CancelToken):Result<long long,long long> {
        let old=bodies.fetch_add(1);
        return Result<long long,long long>.ok(9);
    });
    let late_result=late.join();
    print("late",late_result.unwrap_err(),
          bodies.load(),drops.load());
    // --- all: first error cancels the rest ---
    let scope2=TaskScope.new(runtime);
    let ticks=atomic_long_new(0);
    let defers=atomic_long_new(0);
    let drops2=atomic_long_new(0);
    let t1=Ticket(1,drops2);
    let t2=Ticket(2,drops2);
    let tasks2=Vector<Task<long long>>();
    tasks2.push(scope2.fork<long long,ScopeJobLL>(
        closure once [move t1:Ticket,
                      copy defers:AtomicLong]
        (tok:CancelToken):Result<long long,long long> {
        defer bump(defers);
        return Result<long long,long long>.err(7);
    }));
    tasks2.push(scope2.fork<long long,ScopeJobLL>(
        closure once [move t2:Ticket,
                      copy ticks:AtomicLong,
                      copy defers:AtomicLong]
        (tok:CancelToken):Result<long long,long long> {
        defer bump(defers);
        while tok.check()==0 {
            let rc=tok.sleep_ms(5);
            let old=ticks.fetch_add(1);
        }
        return Result<long long,long long>.err(
            tok.check());
    }));
    let all2=task_all<long long>(move tasks2);
    let ticks_at_error=ticks.load();
    let rc_sleep=async_sleep_ms(40);
    print("all-error",all2.unwrap_err(),
          ticks.load()==ticks_at_error,
          defers.load(),drops2.load(),
          async_live_tasks());
    scope2.wait();
    // --- race: first completion wins, loser cancelled ---
    let scope3=TaskScope.new(runtime);
    let race_defers=atomic_long_new(0);
    let race_tasks=Vector<Task<long long>>();
    race_tasks.push(scope3.fork<long long,ScopeJobLL>(
        closure once [copy race_defers:AtomicLong]
        (tok:CancelToken):Result<long long,long long> {
        defer bump(race_defers);
        let rc=tok.sleep_ms(5000);
        return Result<long long,long long>.err(
            tok.check());
    }));
    race_tasks.push(scope3.fork<long long,ScopeJobLL>(
        closure once [copy race_defers:AtomicLong]
        (tok:CancelToken):Result<long long,long long> {
        defer bump(race_defers);
        let rc=tok.sleep_ms(10);
        return Result<long long,long long>.ok(10);
    }));
    let race=task_race<long long>(move race_tasks);
    print("race",race.unwrap(),race_defers.load(),
          async_live_tasks());
    // race: an error can win.
    let race2_tasks=Vector<Task<long long>>();
    race2_tasks.push(scope3.fork<long long,ScopeJobLL>(
        closure once (tok:CancelToken)
        :Result<long long,long long> {
        return Result<long long,long long>.err(9);
    }));
    race2_tasks.push(scope3.fork<long long,ScopeJobLL>(
        closure once (tok:CancelToken)
        :Result<long long,long long> {
        let rc=tok.sleep_ms(5000);
        return Result<long long,long long>.ok(20);
    }));
    let race2=task_race<long long>(move race2_tasks);
    print("race-error",race2.unwrap_err(),
          async_live_tasks());
    scope3.wait();
    // --- race_ok: first success; all-fail collects ---
    let scope4=TaskScope.new(runtime);
    let ok_tasks=Vector<Task<long long>>();
    ok_tasks.push(scope4.fork<long long,ScopeJobLL>(
        closure once (tok:CancelToken)
        :Result<long long,long long> {
        return Result<long long,long long>.err(5);
    }));
    ok_tasks.push(scope4.fork<long long,ScopeJobLL>(
        closure once (tok:CancelToken)
        :Result<long long,long long> {
        let rc=tok.sleep_ms(20);
        return Result<long long,long long>.ok(33);
    }));
    ok_tasks.push(scope4.fork<long long,ScopeJobLL>(
        closure once (tok:CancelToken)
        :Result<long long,long long> {
        let rc=tok.sleep_ms(5000);
        return Result<long long,long long>.ok(44);
    }));
    let race_ok=task_race_ok<long long>(move ok_tasks);
    print("race-ok",race_ok.unwrap(),
          async_live_tasks());
    let fail_tasks=Vector<Task<long long>>();
    fail_tasks.push(scope4.fork<long long,ScopeJobLL>(
        closure once (tok:CancelToken)
        :Result<long long,long long> {
        let rc=tok.sleep_ms(10);
        return Result<long long,long long>.err(6);
    }));
    fail_tasks.push(scope4.fork<long long,ScopeJobLL>(
        closure once (tok:CancelToken)
        :Result<long long,long long> {
        return Result<long long,long long>.err(5);
    }));
    let all_fail=task_race_ok<long long>(
        move fail_tasks);
    let errors=all_fail.take_err();
    print("race-ok-all-fail",errors.length(),
          errors.at(0),errors.at(1),
          async_live_tasks());
    scope4.wait();
    // --- empty combinators ---
    let empty_all=task_all<long long>(
        Vector<Task<long long>>());
    let empty_vals=empty_all.take();
    let empty_race=task_race<long long>(
        Vector<Task<long long>>());
    let empty_ok=task_race_ok<long long>(
        Vector<Task<long long>>());
    let empty_errors=empty_ok.take_err();
    print("empty",empty_vals.length(),
          empty_race.unwrap_err(),empty_errors.length());
    // --- with_timeout: success and loser stopped ---
    let scope5=TaskScope.new(runtime);
    let fast=scope5.fork_timeout<long long,ScopeJobLL>(
        1000,
        closure once (tok:CancelToken)
        :Result<long long,long long> {
        let rc=tok.sleep_ms(10);
        return Result<long long,long long>.ok(44);
    });
    print("timeout-ok",fast.unwrap());
    let counter=atomic_long_new(0);
    let timeout_defers=atomic_long_new(0);
    let slow=scope5.fork_timeout<long long,ScopeJobLL>(
        30,
        closure once [copy counter:AtomicLong,
                      copy timeout_defers:AtomicLong]
        (tok:CancelToken):Result<long long,long long> {
        defer bump(timeout_defers);
        while tok.check()==0 {
            let rc=tok.sleep_ms(5);
            let old=counter.fetch_add(1);
        }
        return Result<long long,long long>.err(
            tok.check());
    });
    let counter_at_timeout=counter.load();
    let rc_sleep2=async_sleep_ms(40);
    print("timeout",slow.unwrap_err(),
          counter.load()==counter_at_timeout,
          counter_at_timeout>0,timeout_defers.load(),
          async_live_tasks());
    scope5.wait();
    // --- deterministic tie-break race: both yield-only
    // jobs finish inside one 1 ms poll slice, so the
    // lowest fork index wins (labelled tie rule). ---
    let scope6=TaskScope.new(runtime);
    let yield_tasks=Vector<Task<long long>>();
    yield_tasks.push(scope6.fork<long long,ScopeJobLL>(
        closure once (tok:CancelToken)
        :Result<long long,long long> {
        let a=async_yield();
        let b=async_yield();
        let c=async_yield();
        return Result<long long,long long>.ok(100);
    }));
    yield_tasks.push(scope6.fork<long long,ScopeJobLL>(
        closure once (tok:CancelToken)
        :Result<long long,long long> {
        let a=async_yield();
        return Result<long long,long long>.ok(200);
    }));
    let yield_race=task_race<long long>(
        move yield_tasks);
    print("yield-race",yield_race.unwrap(),
          async_live_tasks());
    scope6.wait();
    // --- nested scopes: outer cancel propagates ---
    let outer=TaskScope.new(runtime);
    let inner=TaskScope.with_context(
        outer.context(),runtime);
    let inner_task=inner.fork<long long,ScopeJobLL>(
        closure once (tok:CancelToken)
        :Result<long long,long long> {
        let rc=tok.sleep_ms(5000);
        return Result<long long,long long>.err(
            tok.check());
    });
    let rc_yield=async_yield();
    outer.cancel();
    let inner_result=inner_task.join();
    let inner_token=inner.token();
    print("nested",inner_result.unwrap_err(),
          inner_token.err(),async_live_tasks());
    inner.wait();
    outer.wait();
    // --- deadline scope: err 2 ---
    let deadline_scope=TaskScope.with_timeout(
        context_background(),runtime,30);
    let deadline_task=deadline_scope.fork<
        long long,ScopeJobLL>(
        closure once (tok:CancelToken)
        :Result<long long,long long> {
        let rc=tok.sleep_ms(5000);
        return Result<long long,long long>.err(
            tok.check());
    });
    let deadline_result=deadline_task.join();
    print("deadline",deadline_result.unwrap_err(),
          async_live_tasks());
    deadline_scope.wait();
    // --- scope/task destruction cancels and joins ---
    let report=atomic_long_new(0);
    print("destructor",
          scope_destructor_probe(runtime,report),
          report.load(),async_live_tasks());
    // --- drop unjoined task; join_timeout then join ---
    let scope7=TaskScope.new(runtime);
    let drop_defers=atomic_long_new(0);
    if true {
        let dropped_task=scope7.fork<
            long long,ScopeJobLL>(
            closure once [copy drop_defers:AtomicLong]
            (tok:CancelToken)
            :Result<long long,long long> {
            defer bump(drop_defers);
            let rc=tok.sleep_ms(5000);
            return Result<long long,long long>.err(
                tok.check());
        });
        let rc_yield2=async_yield();
    }
    print("drop-task",drop_defers.load(),
          async_live_tasks());
    let timed=scope7.fork<long long,ScopeJobLL>(
        closure once (tok:CancelToken)
        :Result<long long,long long> {
        let rc=tok.sleep_ms(50);
        return Result<long long,long long>.ok(55);
    });
    let early=timed.join_timeout(5);
    print("join-timeout",early.unwrap_err(),
          timed.is_joined());
    let joined=timed.join();
    print("join-after-timeout",joined.unwrap(),
          timed.is_joined(),async_live_tasks());
    scope7.wait();
    // --- String payload through fork/join ---
    let scope8=TaskScope.new(runtime);
    let string_task=scope8.fork<String,ScopeJobString>(
        closure once (tok:CancelToken)
        :Result<String,long long> {
        let rc=tok.sleep_ms(5);
        return Result<String,long long>.ok(
            String.from("scoped"));
    });
    let string_result=string_task.join();
    let text=string_result.take();
    print("string",text.to_string(),
          async_live_tasks());
    scope8.wait();
    // --- CancelToken direct ---
    let token=CancelToken.child_of(
        context_background());
    print("token-live",token.check(),
          token.is_cancelled());
    let won=token.cancel_cause("stop");
    let again=token.cancel();
    let cause=token.cause();
    print("token-cancel",won,again,token.check(),
          cause.to_string(),token.sleep_ms(5000));
    // --- par_map: bounded refill, order preserved ---
    let scope9=TaskScope.new(runtime);
    let active=atomic_long_new(0);
    let max_active=atomic_long_new(0);
    let jobs=Vector<ScopeJobLL>();
    let i:long long=0;
    while i<6 {
        let value=i;
        jobs.push(closure once
            [copy value:long long,
             copy active:AtomicLong,
             copy max_active:AtomicLong]
            (tok:CancelToken)
            :Result<long long,long long> {
            let now=active.fetch_add(1)+1;
            if now>max_active.load() {
                max_active.store(now);
            }
            let rc=tok.sleep_ms(20);
            let old=active.fetch_sub(1);
            return Result<long long,long long>.ok(
                value*value);
        });
        i=i+1;
    }
    let mapped=scope9.par_map<long long,ScopeJobLL>(
        move jobs,2);
    let squares=mapped.take();
    print("par-map",squares.at(0),squares.at(1),
          squares.at(2),squares.at(3),squares.at(4),
          squares.at(5),max_active.load(),
          active.load(),async_live_tasks());
    // par_map first error: running cancelled,
    // unstarted dropped unrun, captures exact.
    let started=atomic_long_new(0);
    let par_drops=atomic_long_new(0);
    let error_jobs=Vector<ScopeJobLL>();
    let j:long long=0;
    while j<4 {
        let value=j;
        let ticket=Ticket(j,par_drops);
        error_jobs.push(closure once
            [move ticket:Ticket,copy value:long long,
             copy started:AtomicLong]
            (tok:CancelToken)
            :Result<long long,long long> {
            let old=started.fetch_add(1);
            if value==0 {
                return Result<long long,long long>
                    .err(7);
            }
            let rc=tok.sleep_ms(5000);
            return Result<long long,long long>.err(
                tok.check());
        });
        j=j+1;
    }
    let par_error=scope9.par_map<long long,ScopeJobLL>(
        move error_jobs,2);
    print("par-map-error",par_error.unwrap_err(),
          started.load(),par_drops.load(),
          async_live_tasks());
    // par_map bad limit and empty.
    let bad_bodies=atomic_long_new(0);
    let bad_jobs=Vector<ScopeJobLL>();
    bad_jobs.push(closure once
        [copy bad_bodies:AtomicLong]
        (tok:CancelToken):Result<long long,long long> {
        let old=bad_bodies.fetch_add(1);
        return Result<long long,long long>.ok(1);
    });
    let bad=scope9.par_map<long long,ScopeJobLL>(
        move bad_jobs,0);
    let empty_map=scope9.par_map<long long,ScopeJobLL>(
        Vector<ScopeJobLL>(),3);
    let empty_mapped=empty_map.take();
    print("par-map-edges",bad.unwrap_err(),
          bad_bodies.load(),empty_mapped.length(),
          async_live_tasks());
    scope9.wait();
    print("final-live",async_live_tasks());
    return 0;
});
print("run",runtime.run(),main_task.result(),
      async_live_tasks());
'''

EXPECTED = """baseline 1
all 1 2 3 1
late -1002 0 1
all-error 7 true 2 2 1
race 10 2 1
race-error 9 1
race-ok 33 1
race-ok-all-fail 2 6 5 1
empty 0 -1001 0
timeout-ok 44
timeout 2 true true 1 1
yield-race 100 1
nested 1 1 1
deadline 2 1
destructor 7 1 1
drop-task 1 1
join-timeout 2 false
join-after-timeout 55 true 1
string scoped 1
token-live 0 false
token-cancel true false 1 stop 1
par-map 0 1 4 9 16 25 2 0 1
par-map-error 7 2 4 1
par-map-edges -1003 0 0 1
final-live 1
run 0 0 0
"""

PANIC_CHILD = HEAD + r'''
let runtime=AsyncRuntime();
let main_task=runtime.spawn_result(
    closure once [copy runtime:AsyncRuntime]():long long {
    let scope=TaskScope.new(runtime);
    let task=scope.fork_named<long long,ScopeJobLL>(
        "boom-child",
        closure once (tok:CancelToken)
        :Result<long long,long long> {
        if tok.check()==0 {panic("boom-child-panic");}
        return Result<long long,long long>.ok(1);
    });
    let result=task.join();
    print("unreachable",result.unwrap());
    return 0;
});
print("run",runtime.run(),main_task.result());
'''

DOUBLE_JOIN = HEAD + r'''
let runtime=AsyncRuntime();
let main_task=runtime.spawn_result(
    closure once [copy runtime:AsyncRuntime]():long long {
    let scope=TaskScope.new(runtime);
    let task=scope.fork<long long,ScopeJobLL>(
        closure once (tok:CancelToken)
        :Result<long long,long long> {
        return Result<long long,long long>.ok(1);
    });
    let first=task.join();
    print("first",first.unwrap());
    let second=task.join();
    print("unreachable",second.unwrap());
    return 0;
});
print("run",runtime.run(),main_task.result());
'''

NON_SEND_CAPTURE = HEAD + r'''
let runtime=AsyncRuntime();
let scope=TaskScope.new(runtime);
let rc=Rc<long long>.new(3);
let task=scope.fork<long long,ScopeJobLL>(
    closure once [move rc:Rc<long long>]
    (tok:CancelToken):Result<long long,long long> {
    return Result<long long,long long>.ok(1);
});
print(task.id());
'''

NON_SEND_PAYLOAD = HEAD + r'''
closure once send ScopeJobRc(tok:CancelToken)
    :Result<Rc<long long>,long long>;
let runtime=AsyncRuntime();
let scope=TaskScope.new(runtime);
let task=scope.fork<Rc<long long>,ScopeJobRc>(
    closure once (tok:CancelToken)
    :Result<Rc<long long>,long long> {
    return Result<Rc<long long>,long long>.err(1);
});
print(task.id());
'''

BORROW_CAPTURE = HEAD + r'''
let runtime=AsyncRuntime();
let scope=TaskScope.new(runtime);
let value:long long=41;
let task=scope.fork<long long,ScopeJobLL>(
    closure once [borrow value:long long]
    (tok:CancelToken):Result<long long,long long> {
    return Result<long long,long long>.ok(value);
});
print(task.id(),value);
'''

DISCARDED_RESULT = HEAD + r'''
let runtime=AsyncRuntime();
let main_task=runtime.spawn_result(
    closure once [copy runtime:AsyncRuntime]():long long {
    let scope=TaskScope.new(runtime);
    let tasks=Vector<Task<long long>>();
    tasks.push(scope.fork<long long,ScopeJobLL>(
        closure once (tok:CancelToken)
        :Result<long long,long long> {
        return Result<long long,long long>.ok(1);
    }));
    task_all<long long>(move tasks);
    return 0;
});
print(runtime.run(),main_task.result());
'''


def main():
    with tempfile.TemporaryDirectory() as d:
        h = Harness(Path(d))
        h.expect("scope combinators", MAIN, EXPECTED)
        # Same program at -O0: semantics must not depend
        # on optimization (channel payload handling).
        h.expect("scope combinators O0", MAIN, EXPECTED,
                 opt="-O0")
        h.expect_panic("child panic", PANIC_CHILD,
                       "boom-child")
        h.expect_panic("double join", DOUBLE_JOIN,
                       "task already joined")
        h.expect_reject("non-Send capture",
                        NON_SEND_CAPTURE, "not Send")
        h.expect_reject("non-Send payload",
                        NON_SEND_PAYLOAD, "not Send")
        h.expect_reject("borrow capture", BORROW_CAPTURE,
                        "borrow")
        h.expect_reject("discarded result",
                        DISCARDED_RESULT, "must be used")
    # Catalog registration (coordinator regenerates
    # counts; the row itself is this tranche's).
    catalog = (ROOT / "PROFILE_CATALOG.md").read_text()
    check("catalog lists module",
          "`std/task_scope.nx`" in catalog)
    stdlib = (ROOT / "STDLIB.md").read_text()
    check("stdlib lists module",
          "`std/task_scope.nx`" in stdlib)
    print(f"item14_scope: {checks - len(failures)}/{checks} PASS")
    if failures:
        for failure in failures:
            print("FAIL", failure)
        sys.exit(1)


if __name__ == "__main__":
    main()
