# Profiler: CPU, heap, block, fibers, flamegraphs

## The problem

Before 0.110 the only profiling surface was the 0.91
`/debug/pprof/` endpoints: a flat PC histogram, process
stats labelled "not a Go-style allocation-site profile", and
a fiber table. That answers "is it busy?" but not the
questions profiling exists for: which call stack burns CPU,
which site allocates the live heap, which lock or channel
wait stalls the program, and how to look at any of it as a
flamegraph or in `go tool pprof`.

## Why this feature exists

0.110 is the full profiler at Go `runtime/pprof` depth, in
Nox shape. `std/profile.nx` starts and stops four profilers
— CPU sampling with symbolised stacks, heap allocation
sites with in-use tracking through free/realloc,
block/mutex contention by waiting stack, and the fiber
dump with park waits — and exports every kind as text,
folded stacks, and gzip pprof protobuf that
`go tool pprof` reads. `profile_flame_svg` renders folded
stacks as a self-contained flamegraph; `nx profile run`
profiles any seam-linked program through environment
autostart; the web endpoints grow heap/block/mutex/
allocs/flamegraph/symbol beside the 0.91 set. Everything
is opt-in: an unstarted profiler costs one relaxed atomic
load on the alloc/lock hot paths.

```Nox
import "std/profile.nx";
function hot(n:long long):long long {
    let acc:long long=0;
    for i in range(0,n) {acc=acc+i%7;}
    return acc;
}
let started=profile_cpu_start(100);
let sink=hot(30000000);
let text=profile_cpu_stop();
print(started);
print(sink>0);
print(text.contains("cpu profile:"));
let svg=profile_flame_svg(profile_cpu_folded(),"cpu");
print(svg.contains("<svg"));
```

```output
0
true
true
true
```

## What breaks without it

Without stack capture, a flat histogram blames leaf
functions and hides the caller that made them hot. Without
live heap tracking, allocation totals cannot distinguish a
leak from churn. Without contention stacks, a stalled
mutex or channel is invisible until it is a timeout. And
without the pprof wire format, none of it composes with
the tooling Go programmers already use. The gate proof in
`tests/profile.py` checks each kind against known work: a
hot function must top the CPU profile, a known allocation
site must appear with in-use bytes that shrink after drop,
a held mutex and a parked channel receiver must record
their waits, and Go's own pprof must parse the exports.

## Exercise

Build a small program that imports `std/profile.nx`, run
it under `nx profile run -- ./program`, and open
`profile-out/flame.html`. Then start the heap profiler
with rate 10 instead of 1 and compare the labelled
sampled-scaled totals against the exact run.

## Common mistake

Reading the profile as exact truth. CPU sampling is
statistical (100 Hz default), inlined frames appear as
their containing function, line numbers are not read, and
a stripped binary symbolises through `dladdr`/hex only —
every dump header labels its symbol source and dropped
counts. Heap and block tracking must also be started
before the work to be measured, unlike Go's always-on
runtime counters; PROFILE.md states the full contract.
