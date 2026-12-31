# Profiler — Nox Bootstrap 0.110

Full profiler at Go `runtime/pprof` depth, in Nox shape.
`std/profile.nx` is the API, `std/nx_host/profile_core.inc` +
`profile_kinds.inc` are the seam implementation, `nx profile`
is the CLI, and `std/web` serves `/debug/pprof/` endpoints.
Everything is opt-in and off by default; an unstarted
profiler costs one relaxed atomic load on the allocation and
lock hot paths (measured in the 0.110 release report).

## API (`import "std:profile";`)

```Nox
import "std:profile";
let started=profile_cpu_start(100);   // Hz, 1..10000
// ... work ...
let text=profile_cpu_stop();         // flat + folded stacks
let folded=profile_cpu_folded();     // flamegraph input
let proto=profile_cpu_proto();       // go tool pprof input
let svg=profile_flame_svg(folded,"cpu");
let _w=profile_write("cpu.pprof",proto);
```

Start functions return 0 or a negative errno (`-38` ENOSYS
where the platform cannot capture, `-16` EBUSY when already
running or another handler owns SIGPROF). Dump functions
return profile bytes as `String` (binary for `*_proto`);
empty means unavailable or nothing recorded.

- **CPU**: `profile_cpu_start(hz)`, `profile_cpu_stop()`,
  `profile_cpu_samples()`, `profile_cpu_text/folded/proto()`.
  SIGPROF/ITIMER_PROF sampling of process CPU time (all OS
  threads), stacks captured in the handler and symbolised at
  dump time. Default Go rate is 100 Hz; up to 10 kHz is
  accepted, with proportionally higher overhead and drop
  counts reported, never hidden.
- **Heap**: `profile_heap_start(rate)`, `profile_heap_stop()`,
  `profile_heap_text/folded/proto()`, plus the 0.97 counters
  `profile_alloc_count/bytes()`. Rate 1 records every
  allocation exactly (alloc objects/bytes and in-use
  objects/bytes by allocation stack, live-tracked through
  free/realloc); rate N records every Nth allocation and
  dumps scale by N, labelled `sampled-scaled`.
- **Block/mutex**: `profile_block_start(min_ns)`,
  `profile_block_stop()`, `profile_block_text/folded/proto()`
  and the mutex subset `profile_mutex_text/folded/proto()`.
  Records wait count, total delay and max delay by waiting
  stack for Mutex/RwLock, cond/sem/event waits and fiber
  channel/select/join/fd parks. `min_ns` is the recording
  threshold; 1000 skips uncontended fast paths, 0 records
  every wait. Fiber sleep parks are excluded (Go parity).
- **Fibers/threads/process**: `profile_fibers()` (live
  fibers with state, park reason, current wait, total park
  time and park count), `profile_fibers_folded()`,
  `profile_threads()`, `profile_stats()`,
  `profile_symbol(pc)`.
- **Files**: `profile_write(path, data)` (binary-safe),
  `profile_snapshot(dir)` writes cpu/heap/block/mutex/fibers
  in text, folded and proto forms.
- **Flamegraph**: `profile_flame_svg(folded, title)` and
  `profile_flame_html(folded, title)` render any folded
  profile; self-contained, no scripts or external refs.

## Environment autostart and CLI

Any program linking the std seam (importing `std:profile`
or another tier-2 module) honours:

- `NIX_PROFILE=cpu,heap,block` — start before `main`, dump
  at exit (`cpu.txt/.folded/.pprof`, `heap.*`, `block.*`,
  `mutex.txt`, `fibers.txt`).
- `NIX_PROFILE_DIR=path` (default `.`), `NIX_PROFILE_HZ`
  (default 100), `NIX_PROFILE_HEAP_RATE` (default 1).

`nx profile run [--hz N] [--heap-rate N] [--out DIR] -- CMD`
sets that environment, runs CMD, renders `flame.svg` /
`flame.html` from `cpu.folded` and prints the top functions.
`nx profile flame FILE.folded [-o out.svg] [--html out.html]`
and `nx profile top FILE.folded|FILE.pprof` work offline.

## HTTP endpoints (`app.pprof_enabled=true`, default off)

Auth, rate limiting and middleware apply as before.

| Endpoint | Content |
|---|---|
| `/debug/pprof/` | index |
| `/debug/pprof/goroutine` | fiber dump + OS threads (`?format=folded`) |
| `/debug/pprof/heap` | heap site profile + process stats + web counters (`?format=proto\|folded`) |
| `/debug/pprof/allocs` | same site profile, alloc totals first |
| `/debug/pprof/heap/start?rate=N`, `/heap/stop` | heap tracking control |
| `/debug/pprof/block`, `/debug/pprof/mutex` | contention profiles (`?format=proto\|folded`) |
| `/debug/pprof/block/start?min_ns=N`, `/block/stop` | block tracking control |
| `/debug/pprof/profile?seconds=N` | CPU profile, blocks the worker N s (`?format=proto\|folded\|text`, default text) |
| `/debug/pprof/profile/start`, `/profile/stop` | CPU control; stop returns text (`?format=` likewise) |
| `/debug/pprof/flamegraph` | SVG flamegraph of the last CPU profile (409 if none) |
| `/debug/pprof/cmdline`, `/debug/pprof/symbol?pc=0x...` | argv, one-PC symbolisation |

Deviation from Go, labelled: the `profile` endpoint defaults
to text for compatibility with the 0.91 contract; Go clients
pass `?format=proto`. Heap/block tracking must be started
(`heap/start`, `block/start`, the API, or the environment)
before the work to be measured, unlike Go's always-on
runtime counters.

## Formats

- **Folded stacks**: `root;...;leaf value` per line with a
  `# nix-profile ...` header naming the value (samples,
  alloc_bytes, delay_ns, fiber count). Consumed by
  `nx profile flame`, `profile_flame_svg`, and
  flamegraph.pl. Identical symbolised stacks are merged.
- **pprof protobuf**: gzip-compressed `profile.proto`
  (sample types `samples/count` + `cpu/nanoseconds`,
  `alloc_objects/alloc_space/inuse_objects/inuse_space`,
  `contentions/count` + `delay/nanoseconds`; block samples
  carry a `kind` label). Verified readable by
  `go tool pprof` in `tests/profile.py` when Go is present;
  the 0.110 report records the exact proof.
- **Text**: human-readable tables with totals, dropped
  counts and the symbolisation source, never fabricated.

## Symbolisation and limits

Stacks are captured with `backtrace()` (DWARF unwind) and
symbolised at dump time against the ELF `.symtab` of
`/proc/self/exe` plus `dladdr` for shared libraries, so
internal functions name correctly in unstripped binaries —
the same job the panic runtime's embedded table does
in-module. A stripped binary degrades to `dladdr`/hex,
labelled in every dump header. Line numbers are not read
(no DWARF line program): proto locations carry function
names with line 0, and inlined frames appear as their
containing function. Stack depth is capped at 16 frames;
tables are fixed-size (4096 CPU stacks, 2048 heap sites,
1024 block sites, 32768 live allocations) with overflow
counted as dropped. Parked fibers report state/park/wait
but not a captured stack (their stacks are not unwound
from the side); channel waits do record the parking stack
in the block profile. Platform: Linux executed; other
POSIX keeps block profiling with `dladdr` symbolisation
and returns ENOSYS for CPU/heap capture; Windows returns
ENOSYS for the group. Native Windows/macOS execution is
not claimed. This is not a stable/1.0 release.
