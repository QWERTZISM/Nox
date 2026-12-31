# Concurrency performance: sharded queues, pooling, channel fast path (0.119)

## The problem

The 0.115 M:N scheduler put every queue, channel, timer and
spawn under one scheduler mutex. That was simple and safe,
but it meant parallel workers serialized on the lock for
exactly the operations concurrency is made of: spawn,
channel send/receive, yield and completion. Measured
against Go goroutines, parallel CPU work was at parity
while spawn and channels lost by multiples.

## Why this feature exists

0.119 keeps the safe API and the Send/Sync proof exactly as
they were, and moves the complexity into runtime internals:
per-worker run deques with their own spinlocks, a separate
global queue lock, atomic-published task/channel registries,
task records bump-allocated from per-worker arenas, finished
stacks recycled through per-worker caches with batched
refill, and a per-channel lock so buffered send/receive
only touches the channel when no waiter needs waking.
Channel payload slots recycle through a per-thread cache
instead of allocating on every receive. Yield, completion
and local-queue picks no longer take the scheduler lock;
park/wake/timers still serialize there, with CAS-claimed
wake handshakes and an in-flight token count so deadlock
detection cannot fire while a task is between queues.

```Nox
import "std/async.nx";
print(async_set_workers(4));
let runtime=AsyncRuntime();
let ch=AsyncChannel<long long>(128);
let producer=runtime.spawn(closure once
    [copy ch:AsyncChannel<long long>] ():void {
    let i:long long=0;
    while i<1000 { let rc=ch.send(i); i=i+1; }
});
let consumer=runtime.spawn_result(closure once
    [copy ch:AsyncChannel<long long>] ():long long {
    let total:long long=0;
    let i:long long=0;
    while i<1000 {
        let v=ch.recv();
        total=total+v.unwrap();
        i=i+1;
    }
    return total;
});
print("run",runtime.run(),"total",consumer.result());
```

Nothing in user code changes: same spawn form, same channel
semantics (close drains buffered values, destroy makes
handles stale, cancellation is cooperative), same default
single-worker FIFO order.

## What breaks without it

Without sharding, adding workers makes spawn- and
channel-heavy programs slower per operation instead of
faster: every worker queues on one mutex, and the futex
wakeups cost more than the work. Pooling matters for the
same reason — a calloc and an mmap per spawn, and a calloc
per channel receive, are allocator lock traffic that Go's
runtime avoids with per-P caches.

## Exercise

Run `tests/bench_concurrency.py` (or compare spawn/channel
throughput at `NX_ASYNC_WORKERS=1`, 2 and 4) and note which
workloads scale with workers and which are bounded by a
single producer or by ping-pong migration. Then check
`async_steals()` and `async_worker_tasks(i)` to see whether
work actually distributed.

## Common mistake

Expecting more workers to speed up a single-producer spawn
loop or a two-task ping-pong. Those are bounded by one
task's serial work and by partner migration; workers help
when there are many independent tasks or channel partners.
Go still wins several of these microbenchmarks — see the
release report for the honest table.
