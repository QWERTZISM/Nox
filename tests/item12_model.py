#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Item 12 explicit-state model checking + simulation.

Compiles and runs one Nox program using
std/testing_model.nx (ModelChecker, StringModelChecker,
DeterministicRng, SimTrace) plus the item-11 fakes
(std/testing_fakes.nx MemFs/FakeClock/FakeNetwork) and
asserts stdout exactly: PROVED only on full exhaustion
with exact state/transition counts, VIOLATED with an
exact replayable counterexample, BOUNDED (never proved)
under depth/state caps, SAMPLED for a seeded random
walk, UNKNOWN for undecidable predicates/transitions,
and a deterministic simulated service whose trace is
identical across reruns and changes under injected
failure. PROFILE_CATALOG.md rows are the coordinator's
(another child owns that file), so they are not checked
here.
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


def check(name, ok, detail=""):
    global checks
    checks += 1
    if not ok:
        failures.append(f"{name}: {detail}")
        print(f"FAIL {name}: {detail}")


APP = r'''
import "std/testing_model.nx";
import "std/testing_fakes.nx";

function show(label:string,result:ModelResult):void {
    let trace=result.trace_text();
    print(label,result.verdict.to_string(),
          result.state_count(),result.transitions,
          result.max_depth_reached,result.truncated,
          result.goal_reached,result.trace_kind.to_string(),
          trace.to_string(),result.is_proved());
}

// Bounded channel, capacity 3: state = items held.
// Successors in order: send (if room), receive (if any).
function channel():ModelChecker {
    let checker=ModelChecker(
        closure (state:long long):long long {
            let count:long long=0;
            if state<3 {count=count+1;}
            if state>0 {count=count+1;}
            return count;
        },
        closure (state:long long,index:long long)
                :long long {
            if index==0 && state<3 {return state+1;}
            return state-1;
        },
        closure (state:long long):long long {
            if state>=0 && state<=3 {return 1;}
            return 0;
        });
    checker.add_initial(0);
    return move checker;
}

// Buggy mutex: state = a_holds*2+b_holds. Each process
// toggles its own flag; acquire ignores the other
// holder, so state 3 (both hold) is reachable.
function mutex():ModelChecker {
    let checker=ModelChecker(
        closure (state:long long):long long {return 2;},
        closure (state:long long,index:long long)
                :long long {
            if index==0 {
                if state>=2 {return state-2;}
                return state+2;
            }
            if state%2==1 {return state-1;}
            return state+1;
        },
        closure (state:long long):long long {
            let holders:long long=state%2;
            if state>=2 {holders=holders+1;}
            if holders<=1 {return 1;}
            return 0;
        });
    checker.add_initial(0);
    return move checker;
}

function unbounded():ModelChecker {
    let checker=ModelChecker(
        closure (state:long long):long long {return 1;},
        closure (state:long long,index:long long)
                :long long {return state+1;},
        closure (state:long long):long long {return 1;});
    checker.add_initial(0);
    return move checker;
}

// 0->[1,2], 1->[3], 3->[5 bad], 2->[4 bad]: BFS finds
// the shallow counterexample, DFS the deep one.
function branching():ModelChecker {
    let checker=ModelChecker(
        closure (state:long long):long long {
            if state==0 {return 2;}
            if state==1 || state==2 || state==3 {
                return 1;
            }
            return 0;
        },
        closure (state:long long,index:long long)
                :long long {
            if state==0 {return index+1;}
            if state==1 {return 3;}
            if state==3 {return 5;}
            return 4;
        },
        closure (state:long long):long long {
            if state==4 || state==5 {return 0;}
            return 1;
        });
    checker.add_initial(0);
    return move checker;
}

function int_models():void {
    // (1) Fully explored bounded channel => PROVED.
    let proved=channel();
    proved.set_goal(closure (state:long long)
            :long long {
        if state==3 {return 1;}
        return 0;
    });
    let r1=proved.check();
    print("channel-states",r1.states.at(0),r1.states.at(1),
          r1.states.at(2),r1.states.at(3));
    show("channel-proved",move r1);
    let r1b=proved.check();
    show("channel-proved-again",move r1b);
    // Exact state cap still exhausts => still PROVED.
    let capped_exact=channel();
    let bounds_ok=capped_exact.set_bounds(-1,4);
    let bounds_bad=capped_exact.set_bounds(-2,0);
    print("bounds",bounds_ok,bounds_bad);
    show("channel-cap-exact",capped_exact.check());
    // Goal proved no_goal is its own verdict.
    let no_goal=channel();
    no_goal.set_goal(closure (state:long long)
            :long long {
        if state==99 {return 1;}
        return 0;
    });
    show("channel-goal-no_goal",no_goal.check());

    // (2) Buggy mutex => exact counterexample, replayed.
    let buggy=mutex();
    let r2=buggy.check();
    let replay_good=buggy.replay(r2.trace.clone());
    let bad_trace=Vector<long long>();
    bad_trace.push(0);
    bad_trace.push(3);
    let replay_bad=buggy.replay(move bad_trace);
    let prefix=Vector<long long>();
    prefix.push(0);
    prefix.push(2);
    let replay_prefix=buggy.replay(move prefix);
    let early=Vector<long long>();
    early.push(0);
    early.push(2);
    early.push(3);
    early.push(1);
    let replay_early=buggy.replay(move early);
    print("mutex-replay",replay_good,replay_bad,
          replay_prefix,replay_early);
    show("mutex-violated",move r2);

    // BFS vs DFS find different counterexamples.
    let bfs=branching();
    show("branching-bfs",bfs.check());
    let dfs=branching();
    dfs.set_dfs(true);
    show("branching-dfs",dfs.check());

    // (3) Caps on an unbounded model => BOUNDED only.
    let deep=unbounded();
    let deep_bounds=deep.set_bounds(5,0);
    print("deep-bounds",deep_bounds);
    show("unbounded-depth-bounded",deep.check());
    let wide=unbounded();
    let wide_bounds=wide.set_bounds(-1,4);
    print("wide-bounds",wide_bounds);
    show("unbounded-state-bounded",wide.check());
    // Bounded even though the goal was reached.
    let bounded_goal=channel();
    bounded_goal.set_goal(closure (state:long long)
            :long long {
        if state==3 {return 1;}
        return 0;
    });
    let bg_bounds=bounded_goal.set_bounds(3,0);
    print("bounded-goal-bounds",bg_bounds);
    show("channel-depth3-bounded",bounded_goal.check());

    // UNKNOWN: undecidable invariant, transitions, and
    // a model with no initial state.
    let unknown_inv=ModelChecker(
        closure (state:long long):long long {return 1;},
        closure (state:long long,index:long long)
                :long long {return state+1;},
        closure (state:long long):long long {
            if state==2 {return -1;}
            return 1;
        });
    unknown_inv.add_initial(0);
    let r_unknown=unknown_inv.check();
    print("unknown-inv-state",r_unknown.has_unknown,
          r_unknown.unknown_state);
    show("unknown-invariant",move r_unknown);
    let unknown_next=ModelChecker(
        closure (state:long long):long long {
            if state==1 {return -1;}
            return 1;
        },
        closure (state:long long,index:long long)
                :long long {return state+1;},
        closure (state:long long):long long {return 1;});
    unknown_next.add_initial(0);
    show("unknown-transitions",unknown_next.check());
    let no_initial=ModelChecker(
        closure (state:long long):long long {return 0;},
        closure (state:long long,index:long long)
                :long long {return state;},
        closure (state:long long):long long {return 1;});
    show("unknown-no-initial",no_initial.check());
    let bad_budget=channel();
    show("sample-bad-budget",bad_budget.sample(1,-1));

    // (4) Seeded random walk => SAMPLED, exact trace.
    let sampled=channel();
    let r_sample=sampled.sample(42,10);
    print("sample-seed",r_sample.seed,
          r_sample.states.at(0),r_sample.states.at(1),
          r_sample.states.at(2),r_sample.states.at(3));
    show("channel-sampled",move r_sample);
    let sampled_again=channel();
    show("channel-sampled-again",
         sampled_again.sample(42,10));
    // A sampled violation is VIOLATED, never SAMPLED.
    let sampled_bug=ModelChecker(
        closure (state:long long):long long {return 1;},
        closure (state:long long,index:long long)
                :long long {return state+1;},
        closure (state:long long):long long {
            if state<3 {return 1;}
            return 0;
        });
    sampled_bug.add_initial(0);
    show("sampled-violated",sampled_bug.sample(9,10));
}

function string_models():void {
    // a->[b,c], b->[c], c terminal; goal c.
    let checker=StringModelChecker(
        closure (state:String):long long {
            if state.equals_text("a") {return 2;}
            if state.equals_text("b") {return 1;}
            return 0;
        },
        closure (state:String,index:long long):String {
            if state.equals_text("a") && index==0 {
                return String.from("b");
            }
            return String.from("c");
        },
        closure (state:String):long long {return 1;});
    checker.add_initial("a");
    checker.set_goal(closure (state:String):long long {
        if state.equals_text("c") {return 1;}
        return 0;
    });
    show("keys-proved",checker.check());
    let key_bounds=checker.set_bounds(0,0);
    print("keys-bounds",key_bounds);
    show("keys-bounded",checker.check());

    // String-key buggy mutex.
    let buggy=StringModelChecker(
        closure (state:String):long long {
            if state.equals_text("both") {return 1;}
            return 2;
        },
        closure (state:String,index:long long):String {
            if state.equals_text("idle") {
                if index==0 {
                    return String.from("held-a");
                }
                return String.from("held-b");
            }
            if state.equals_text("both") {
                return String.from("idle");
            }
            if index==0 {return String.from("idle");}
            return String.from("both");
        },
        closure (state:String):long long {
            if state.equals_text("both") {return 0;}
            return 1;
        });
    buggy.add_initial("idle");
    let trace=Vector<String>();
    trace.push(String.from("idle"));
    trace.push(String.from("held-a"));
    trace.push(String.from("both"));
    let replay_good=buggy.replay_keys(move trace);
    let bad=Vector<String>();
    bad.push(String.from("idle"));
    bad.push(String.from("both"));
    let replay_bad=buggy.replay_keys(move bad);
    print("keys-replay",replay_good,replay_bad);
    show("keys-violated",buggy.check());
}

// (5) Deterministic simulation over item-11 fakes: a
// price-polling service. Each step advances FakeClock
// by a seeded amount, fetches via FakeNetwork, appends
// the body (or ERR) to a MemFs log, and records the
// event. fail_at >= 0 injects one 503 at that step.
function simulate(seed:long long,fail_at:long long)
        :SimTrace {
    let net=FakeNetwork();
    net.register_text("GET /price","42");
    let fs=MemFs();
    let clock=FakeClock.starting_at(1000000000);
    let rng=DeterministicRng(seed);
    let trace=SimTrace();
    let failures:long long=0;
    for step in range(0,5) {
        let advanced=clock.advance_ms(
            10+rng.next_below(50));
        assert(advanced.is_ok());
        if step==fail_at {net.fail_next(503);}
        let response=net.send_text("GET /price");
        let line=String.from("step=");
        line.append_i64(step);
        line.append(" t=");
        line.append_i64(clock.now_ms());
        if response.is_ok() {
            let body=response.take();
            line.append(" price=");
            line.append_owned(body.clone());
            let written=fs.append_text("log.txt",
                body.to_string());
            assert(written.is_ok());
        }else {
            failures=failures+1;
            line.append(" error=");
            line.append_i64(
                (long long)response.unwrap_err());
            let written=fs.append_text("log.txt","ERR");
            assert(written.is_ok());
        }
        let size=fs.size("log.txt");
        line.append(" bytes=");
        line.append_i64(size.unwrap());
        trace.record(line.to_string());
    }
    let outcome=String.from("outcome=");
    if failures==0 {
        outcome.append("ok");
    }else {
        outcome.append("degraded");
    }
    outcome.append(" requests=");
    outcome.append_i64(net.request_count());
    outcome.append(" files=");
    outcome.append_i64(fs.count());
    let size=fs.size("log.txt");
    outcome.append(" bytes=");
    outcome.append_i64(size.unwrap());
    trace.record(outcome.to_string());
    return move trace;
}

function simulation():void {
    let first=simulate(7,-1);
    let second=simulate(7,-1);
    let first_text=first.text_copy();
    let second_text=second.text_copy();
    print("sim-identical",
          first_text.equals_owned(second_text.clone()),
          first.count(),second.count());
    let first_digest=first.digest_text();
    let second_digest=second.digest_text();
    print("sim-digest",first_digest.to_string(),
          first_digest.equals_owned(
              second_digest.clone()));
    print("sim-trace-begin");
    print(first_text.to_string());
    print("sim-trace-end");
    let degraded=simulate(7,2);
    let degraded_text=degraded.text_copy();
    print("sim-degraded-differs",
          degraded_text.equals_owned(first_text.clone()),
          degraded.count());
    let degraded_digest=degraded.digest_text();
    print("sim-degraded-digest",
          degraded_digest.to_string());
    print("sim-degraded-begin");
    print(degraded_text.to_string());
    print("sim-degraded-end");
}

int_models();
string_models();
simulation();
'''

# Every line derived by hand from the model definitions
# (BFS/DFS discovery order, edge counts, xorshift64 walk
# and clock advances replicated independently), not
# copied from a run.
EXPECTED = """\
channel-states 0 1 2 3
channel-proved PROVED 4 6 3 false true goal 0->1->2->3 true
channel-proved-again PROVED 4 6 3 false true goal 0->1->2->3 true
bounds true false
channel-cap-exact PROVED 4 6 3 false false none  true
channel-goal-no_goal GOAL_UNREACHABLE 4 6 3 false false none  false
mutex-replay 1 -1 0 -3
mutex-violated VIOLATED 4 4 2 false false counterexample 0->2->3 false
branching-bfs VIOLATED 5 4 2 false false counterexample 0->2->4 false
branching-dfs VIOLATED 5 4 3 false false counterexample 0->1->3->5 false
deep-bounds true
unbounded-depth-bounded BOUNDED 6 5 5 true false none  false
wide-bounds true
unbounded-state-bounded BOUNDED 4 4 3 true false none  false
bounded-goal-bounds true
channel-depth3-bounded BOUNDED 4 5 3 true true goal 0->1->2->3 false
unknown-inv-state true 2
unknown-invariant UNKNOWN 3 2 2 false false unknown 0->1->2 false
unknown-transitions UNKNOWN 2 1 1 false false unknown 0->1 false
unknown-no-initial UNKNOWN 0 0 0 false false none  false
sample-bad-budget UNKNOWN 0 0 0 false false none  false
sample-seed 42 0 1 2 3
channel-sampled SAMPLED 4 10 10 true false sample 0->1->0->1->2->3->2->1->0->1->0 false
channel-sampled-again SAMPLED 4 10 10 true false sample 0->1->0->1->2->3->2->1->0->1->0 false
sampled-violated VIOLATED 4 3 3 false false counterexample 0->1->2->3 false
keys-proved PROVED 3 3 1 false true goal a->c true
keys-bounds true
keys-bounded BOUNDED 1 0 0 true false none  false
keys-replay 1 -1
keys-violated VIOLATED 4 4 2 false false counterexample idle->held-a->both false
sim-identical true 6 6
sim-digest 2440348242963228031 true
sim-trace-begin
step=0 t=1048 price=42 bytes=2
step=1 t=1082 price=42 bytes=4
step=2 t=1136 price=42 bytes=6
step=3 t=1189 price=42 bytes=8
step=4 t=1203 price=42 bytes=10
outcome=ok requests=5 files=1 bytes=10

sim-trace-end
sim-degraded-differs false 6
sim-degraded-digest 8334300035383556903
sim-degraded-begin
step=0 t=1048 price=42 bytes=2
step=1 t=1082 price=42 bytes=4
step=2 t=1136 error=503 bytes=7
step=3 t=1189 price=42 bytes=9
step=4 t=1203 price=42 bytes=11
outcome=degraded requests=5 files=1 bytes=11

sim-degraded-end
"""

def build(src_text, src_name, exe):
    src = ROOT / src_name
    src.write_text(src_text)
    env = dict(os.environ)
    local = str(Path.home() / "workspace/llvm-local/root/usr/lib"
                "/x86_64-linux-gnu")
    env["LIBRARY_PATH"] = local + ":" + env.get("LIBRARY_PATH", "")
    try:
        return subprocess.run(
            [FRONTEND, "build", str(src), "--audit-heap", "-O2",
             "-o", str(exe)],
            capture_output=True, text=True, timeout=300, cwd=ROOT,
            env=env)
    finally:
        src.unlink(missing_ok=True)


def main():
    module = ROOT / "std" / "testing_model.nx"
    lines = len(module.read_text().splitlines())
    check("module under 600 lines", lines < 600, f"{lines} lines")
    with tempfile.TemporaryDirectory() as d:
        tmp = Path(d)
        exe = tmp / "modelapp"
        r = build(APP, ".item12-model.nx", exe)
        check("model build", r.returncode == 0,
              (r.stdout + r.stderr)[:2000])
        if r.returncode == 0:
            q = subprocess.run([str(exe)], capture_output=True,
                               text=True, timeout=60, cwd=ROOT)
            check("model rc", q.returncode == 0, q.stderr[-500:])
            check("model heap", "0 live blocks" in q.stderr,
                  q.stderr[-300:])
            check("model exact stdout", q.stdout == EXPECTED,
                  f"got:\n{q.stdout}\nwant:\n{EXPECTED}")
    print(f"item12_model: {checks - len(failures)}/{checks} checks passed")
    if failures:
        sys.exit(1)


if __name__ == "__main__":
    main()
