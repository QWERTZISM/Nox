# Concurrency: M:N scheduler, work stealing, preemption (0.115)

## The problem

Async tasks (`std/async.nx`) started as cooperative fibers on
one OS thread (0.78): a task that never yielded starved every
other task, and CPU work could not use more than one core.
0.115 closes both gaps while keeping the default behaviour
byte-for-byte the old FIFO order.

## Why this feature exists

Servers and pipelines need every core and need a runaway
task to not freeze timers, health checks and other
requests. Go gets both from goroutines, work stealing and
async preemption; 0.115 gives Nox the same three mechanisms
with compile-time Send/Sync checking on top.

## Workers and work stealing

```Nox
import "std/async.nx";
print(async_set_workers(4));
let runtime=AsyncRuntime();
let t=runtime.spawn(closure once ():void {
    print("hello from a task");
});
print(runtime.run());
print("steals",async_steals(),"stolen",async_stolen_tasks());
```

`async_set_workers(n)` (1..64, or `NX_ASYNC_WORKERS`) before
`run()` sizes the pool; the `run()` caller is worker 0.
Each worker owns a run deque; spawns/wakes from outside a
worker go to a global queue, and an idle worker steals half
of the busiest peer deque. Spawn works from any task or OS
thread, and tasks may migrate between workers — captures
must be `Send` and shared state `Sync`, checked at compile
time. `async_worker_tasks(i)` shows the distribution.

## Preemption

Preemption is on by default with a 10 ms quantum
(`async_set_preemption(on, quantum_ms)`,
`NX_ASYNC_PREEMPT=0` disables). A timer thread sends SIGURG
to a worker whose task overran its quantum while other work
is ready or a timer expired; the handler switches to the
scheduler only when the interrupted PC is inside
compiler-generated code, so a CPU hog that never yields
cannot starve tickers, timers or join timeouts, while
seam/libc critical sections are never interrupted
mid-operation. Limits, labelled: a stripped binary has no
symtab, so preemption reports unavailable and tasks stay
cooperative; extern/FFI code is not preempted; cancellation
is still cooperative (preemption is not a kill); a panic in
a task still kills the process, naming the task.

## Choosing workers

Default 1 preserves deterministic FIFO order for existing
programs. Set workers to your core count for CPU-parallel
tasks and channel-heavy pipelines; the benchmark in
`tests/bench_concurrency.py` compares against Go goroutines
(spawn, channels, ping-pong, parallel CPU, preemption
latency, RAM per task) — see the release report for the
honest table, including where Go still wins.

## What breaks without it

With one cooperative thread, one CPU-bound task delays
every ticker, timeout and channel partner behind it, and
parallel speedup is exactly 1x no matter how many cores
the machine has. Work stealing is what keeps workers busy
when spawn patterns are imbalanced: without it, tasks
queued on a busy worker wait while other workers idle.

## Exercise

Spawn eight CPU tasks that each sum a xorshift loop, run
with `async_set_workers(1)`, then 2 and 4, and compare
elapsed time and `async_worker_tasks(i)`. Then add a hog
task that never yields beside a 10 ms ticker and print the
ticker's worst gap with preemption on and off
(`NX_ASYNC_PREEMPT=0`).

## Common mistake

Holding a `Mutex` across `await`/sleep: the lock stays
held while the task is parked, blocking that worker (and
deadlocking outright with one worker if the holder waits
for a task that needs the lock). Keep critical sections
await-free, and remember tasks migrate — owner identity is
the task, not the OS thread.
