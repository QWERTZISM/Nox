# Race detection in Nox (0.92 assessment)

Go's `-race` is a runtime detector built into the compiler:
every memory access is instrumented against shadow memory
and races are reported with both stacks. Nox 0.92 does
**not** claim an equivalent built-in detector. What it has,
in order of strength:

1. **Compile-time Send/Sync proof (0.79).** Values crossing
   thread/fiber/channel boundaries are checked: `!Send`
   payloads are rejected at the spawn/send site, shared
   mutation goes through `Mutex`/`RwLock`/`Atomic*`/`Arc`
   or the 0.92 `SyncMap`/`Pool`/`Once`/`WaitGroup`, and
   `Context`/`CancelFunc` are `Send+Sync` with all shared
   state behind the seam lock/event. `unsafe impl` sites
   are auditable (`--audit-send-sync`, lint L011). This is
   stronger than `-race` where it applies — the race is a
   compile error — and silent where it does not: plain
   shared statics accessed from `parallel_run` workers or
   thread jobs through raw addresses are outside the proof
   (`--strict-threads` rejects some of those shapes).

2. **TSan corpus + report tool (0.92).**
   `tools/race_report.py program.nx` compiles the program
   to an object, links it with `gcc -fsanitize=thread`
   plus the C seams, runs it, and reports
   `WARNING: ThreadSanitizer` findings (exit 0 clean,
   1 race/program failure, 2 toolchain unavailable —
   labelled, never a pass; `--json` for tooling). The
   gate corpus (`tests/context_concurrency.py`) runs the
   0.92 concurrency surface — context cancellation across
   OS threads, `SyncMap`, `Pool`, `Once`, `WaitGroup`,
   thread errgroup — under TSan and requires clean, and
   requires a deliberately racy shared-static program to
   be reported. Earlier corpora (`tests/alloc_race.py`,
   `tests/send_sync.py`) cover atomics/mutex/allocator.

## Limits, labelled

- TSan checks executed paths only, like `-race`; coverage
  is the corpus you run, not a proof.
- Instrumentation is on emitted code + seam C, so a report
  may name seam internals; there is no Nox-level stack
  symbolization beyond what `-g` provides.
- Fibers default to one cooperative worker: interleaving
  bugs there are logical races, not data races. With
  `async_set_workers(n>1)` (0.115) tasks run truly in
  parallel and may migrate/preempt; the Send/Sync proof is
  the compile-time guard and the TSan corpus in
  tests/concurrency.py (parallel mutex/channel/atomics,
  preemption disabled for the corpus) must stay clean.
  Plain shared statics remain outside the proof.
- TSan needs gcc with the thread sanitizer and can abort
  before `main` on some ASLR/kernel layouts; the tool
  retries under `setarch -R` and never retries away a real
  warning. Windows/macOS race reporting is not claimed.
- A native shadow-memory detector in the frontend remains
  future work; it would need instrumentation in both
  frontends and the runtime, which is a tranche of its own.
