# Async fibers

## The problem

A program that waits on many things at once — sockets, timers,
other tasks — either blocks an OS thread per wait or turns into
a callback maze where local state has to be packed into structs
by hand. Threads are heavy (megabytes of stack, kernel
scheduling) and share memory, so every shared value needs a
lock.

## Why this feature exists

Async fibers (0.78) give each task its own stack and run tasks
cooperatively on one OS thread: a task runs until it yields,
sleeps, or waits on a channel, a timer, or a file descriptor,
then the scheduler runs the next ready task. Because the whole
stack is preserved, ordinary local variables and closure
captures simply live across waits, and because only one task
runs at a time, shared state needs no locks.

## What breaks without it

Without fibers, waiting code must be split into callbacks with
explicit state structs (the pre-0.78 `std/nx/asyncio.nx` shape),
or pay for an OS thread per concurrent wait. Cancellation and
timeouts become conventions instead of scheduler operations.

## Syntax

There is no new spawn syntax: `runtime.spawn` takes a
`closure once` job, so capture rules are the closure rules —
`copy`/`move` captures may escape into a task, `borrow` captures
are compile errors. Channels are typed; capacity 0 is
rendezvous, capacity above 0 is a bounded buffer whose `send`
parks when full.

```Nox
import "std/async.nx";
let runtime=AsyncRuntime();
let ch=AsyncChannel<long long>(1);
let producer=runtime.spawn(
    closure once [copy ch:AsyncChannel<long long>] ():void {
        let a=ch.send(40);
        let b=ch.send(2);
    });
let consumer=runtime.spawn_result(
    closure once [copy ch:AsyncChannel<long long>] ():long long {
        let x=ch.recv();
        let y=ch.recv();
        return x.unwrap()+y.unwrap();
    });
print(runtime.run());
print(consumer.result());
```
```output
0
42
```

Status codes are small integers everywhere: 0 ok, 1 cancelled,
2 timeout, 3 channel closed, 4 would block, 5 deadlock.
`async_select` waits on several channels at once with a timeout
arm; `AsyncScope` joins a group of tasks and cancels them on
timeout or scope exit; `async_await_readable` parks until a
file descriptor is ready (epoll). Cancellation is cooperative:
it is observed at yield/sleep/channel/select/join/fd waits, and
`defer`/destructor cleanup then runs exactly as on normal
return.

## Exercise

Spawn two tasks that each sleep (30 ms and 5 ms) and print
their name when they wake, then predict the print order before
running.

Solution: the 5 ms task prints first — sleeping parks the task
instead of blocking the thread, so the scheduler runs whichever
timer expires first.

## Common mistake

Capturing a local by `borrow` into a spawned job: the compiler
rejects it with a cannot-escape error, because the task may run
after the local's scope ends. Capture by `copy` for scalars and
handles (channels, runtimes and tasks are copyable handles), or
by `move` for owned values. A second mistake is expecting a
task that never awaits to be cancellable: cancellation is
observed only at await points, by design.
