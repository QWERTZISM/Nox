# Testing — Go parity (0.97)

`import "std/testing.nx";` is the facade over the test
runner (`std/testing_core.nx`), benchmarks
(`std/testing_bench.nx`), fuzzing (`std/fuzz.nx`) and
coverage (`std/coverage.nx`). HTTP testing is the separate
`import "std/httptest.nx";`, like Go's separate
`net/http/httptest` package, so non-web tests do not pull
the web framework. Proof is in `tests/testing.py`
(loopback only); a worked example is `examples/testing.nx`.

There is no test discovery: no reflection and no `_test.nx`
scanning by the compiler, so tests, benchmarks and fuzz
targets are closure values registered explicitly with a
runner. That is the headline divergence from `go test`,
and it is labelled wherever it matters below.

## Test runner (`std/testing_core.nx`)

```Nox
let runner=TestRunner();
runner.set_verbose(true);
runner.add("TestAdd",closure (t:TestT):void {
    let _a=t.expect_eq_long(add(1,2),3);
    let _b=testing_subtest(t.clone(),"negative",
        closure (sub:TestT):void {
        let _c=sub.expect_eq_long(add(-1,-2),-3);
    });
    testing_subtest_parallel(t.clone(),"par",
        closure (sub:TestT):void {
        let _d=sub.expect_true(true,"ok");
    });
    t.cleanup(closure once ():void { /* teardown */ });
});
runner.add_parallel("TestParallel",closure (t:TestT):void {});
let table=TestTable();
table.add("one","1","one");
runner.add_table("TestTable",move table,
    closure (t:TestT,input:String):String {
    return String.from("one");
});
let report=runner.run();   // prints, returns TestReport
// report.passed/failed/skipped/total()/ok()/exit_code()
```

- `TestT` is a shared-state handle (clone shares, like
  `std/context`); bodies record through methods, Go style.
  `t.error`/`t.error_at(file,line,msg)` record and
  continue; `t.fatal` records and stops further assertions
  and returns false — there is no `runtime.Goexit`
  unwinding, so the body must return itself
  (`if !t.require_eq_long(a,b) {return;}`).
  `t.skip`/`t.skip_if` mark skipped (a skip after a failure
  does not hide the failure). `t.log`, `t.helper` (counted;
  no caller location — Nox has no caller introspection),
  `t.cleanup` (LIFO, after body and parallel subtests),
  `t.temp_dir` (fresh `/tmp` dir, removed when empty by
  cleanup), `t.setenv` (restored on cleanup; not
  parallel-safe, as in Go), `t.deadline_remaining_ms`.
- Assertions: `expect_true/false/eq_long/ne_long/eq_text/
  contains/near` record `got X, want Y`; `require_true/
  eq_long/eq_text` are the fatal forms. All return bool.
- Subtests are the free functions `testing_subtest(t, name,
  body):bool` and `testing_subtest_parallel(t, name,
  body)`, not `t.run` methods: the frontend has no forward
  type references, so `TestT` cannot name the `TestBody`
  closure type that names `TestT`. A failing subtest fails
  the parent; reports indent Go-style (`=== RUN`,
  `--- PASS/FAIL/SKIP: Name (0.00s)`).
- Parallel tests (`add_parallel`, parallel subtests) run
  on OS threads; captures are Send-checked by the closure
  type. Sequential tests run first, then parallel ones,
  like Go. Parallel subtests spawn immediately and join
  when the parent case ends, so siblings also run
  concurrently with the rest of the parent body. Report
  blocks append in completion order; counts are exact.
  Thread-spawn failure counts as a failure, never a
  silent drop.
- Table tests: `TestTable` rows (name/input/expected as
  text) run as subtests of one parent, comparing the
  `TableBody` result with expected. Sequential; the
  filter applies to the parent name.
- Runner options: `set_verbose`, `set_filter` (Go `-run`
  shape: glob `*`/`?`, plain text is a substring search;
  Go uses regexp — labelled subset), `set_shuffle(seed)`
  (deterministic Fisher-Yates), `set_timeout_ms`
  (per-test deadline measured and reported as failure when
  exceeded; the body is not interrupted — no safe thread
  kill — labelled divergence from Go's `-timeout` panic).
- A panic in any test kills the process (0.80 contract);
  it is not recovered into a failure. Run crash-prone
  suites in a subprocess if isolation matters.

## Benchmarks (`std/testing_bench.nx`)

```Nox
let benches=BenchRunner();
benches.set_benchtime_ms(1000);   // Go default
benches.add("AllocString",closure (b:BenchB):long long {
    let total:long long=0;
    for i in range(0,b.n()) {
        let text=String.from("hello benchmark world");
        total=total+text.length();
    }
    return total;   // sink: work cannot be optimised away
});
let out=benches.run();
// BenchmarkAllocString-4  2000000  39.80 ns/op  31 B/op  1.00 allocs/op
```

Calibration mirrors Go: start at n=1, predict the n for
benchtime, round to 1/2/3/5×10^k, grow at least 20% and
at most 100× per step, cap at `set_max_n` (default 1e9).
The body returns a checksum sink (printed with
`set_verbose(true)`); Go relies on side effects instead —
labelled. `b.set_bytes` adds MB/s, `b.reset_timer` /
`start_timer` / `stop_timer` exclude setup from both time
and allocation snapshots, `b.skip`/`b.fatal` mirror
`TestT`. Sub-benchmarks are `add` with `/` in the name.

`allocs/op` and `B/op` come from seam counters
(`nx2_alloc_count`/`nx2_alloc_bytes`): weak
`malloc`/`calloc`/`realloc`/`free` interposition on
Linux/glibc counting public allocator calls from the
program and linked libraries (Nox `alloc()` lowers to
`calloc`, growth to `realloc`), forwarding to the next
definition via `dlsym(RTLD_NEXT)` — libc normally,
ThreadSanitizer's allocator under `--race`, so counting
works there too. Allocations inside libc/OpenSSL through
internal entry points are not counted. Where the
counters are unavailable — Windows, macOS, musl — the
line says `allocs n/a` instead of inventing numbers.

## Fuzzing (`std/fuzz.nx`)

```Nox
let engine=FuzzEngine();
engine.set_seed(42);
engine.add_seed_text("hello");       // Go f.Add
engine.add_dictionary("BUG");
engine.set_corpus_dir("testdata/fuzz");
let result=engine.run(closure (data:String):long long {
    if data.find("BUG")>=0 {return 7;}   // non-zero = failure
    return 0;
},200000,0);   // iteration budget, ms budget (0 = none)
print(result.report().to_string());
```

Seeds run first, then deterministic mutation (xorshift64,
reproducible from the seed; shifts/xor only because Nox
checked arithmetic has no wrapping multiply): bit flip,
byte set (incl. 0/127/255), insert, delete slice, splice
two corpus entries, truncate, extend, byte arithmetic,
dictionary insert. Feedback is coverage: when the target
records `cover_line`/`cover_branch` hits, an input
covering a new point joins the corpus and is persisted.
Budgets are iterations and/or wall time; both unbounded
is rejected (failure code 4202) rather than looping
forever. On failure the input is minimised by delta
debugging (chunk removal, then byte-value simplification
toward 0/`a`) while the same failure code reproduces, and
the minimised input joins and persists to the corpus.

Corpus files are one per entry, named by FNV-1a hash,
hex-encoded content (Go stores raw bytes with a header;
hex keeps entries diffable and NUL-safe through text
APIs — labelled). `load_corpus(dir)` reads them back
(err 4203 unlistable directory; non-hex files skipped);
hex decode errors are 4201. A panic/trap in the target
kills the process: there is no in-process crash
isolation, so crash-fuzzing untrusted parsers belongs in
a subprocess harness replaying the corpus.

## Coverage (`std/coverage.nx`, `nx cover`)

Go gets coverage from compiler instrumentation
(`go test -coverprofile`). Nox has no such rewrite yet, so
coverage points are explicit:

```Nox
cover_register_line("demo.nx",2);
cover_register_branch("demo.nx",3,"then");
cover_line("demo.nx",2);
cover_branch("demo.nx",3,"then");
let report=cover_report();          // per-file + total %
let written=cover_write_profile("cover.out");
cover_shutdown_global();
```

`CoverRegistry` is the explicit-object form (register/
hit/merge/reset/clone, `line_percent`/`branch_percent`,
`report()`, `profile_text()`); the `cover_*` functions
are the thread-safe process default. The profile is Go
coverprofile syntax (`mode: count`, then
`file:line.1,line.2 1 count`), with branch points
carrying a trailing `#branch:arm` marker Go does not
have.

`nx cover cover.out src... [--min-line PCT]
[--min-branch PCT] [--format text|json]`
(`tools/coverage.py`) merges a profile against sources:
the denominator is enumerated by a lexical scan
(executable lines; `if` then/else, `while`/`for`
body/exit, match-arm branch points), so coverage is
computed against the source, not only against registered
points. The scan is heuristic, not semantic —
multi-statement lines count once, declarations are
excluded by rule — and a point nobody registered or
scanned for is invisible. Exit 1 when a threshold is
missed. No claim of compiler instrumentation.

## httptest (`std/httptest.nx`)

```Nox
let recorder=HttptestRecorder<Api>(make_app());
let result=recorder.get_result("/users/ali");
let _a=httptest_expect_status(t.clone(),result,200);
let _b=httptest_expect_body_contains(t.clone(),
    recorder.get_result("/hello"),"hello");

let server=httptest_new_server<Api>(make_app()).take();
let resp=server.get("/hello").take();   // live loopback
server.close();
```

- Recorder: in-process dispatch through the full
  `WebServer` stack (middleware, routing, observability
  opt-ins), no sockets. `serve(ctx)` returns the
  `WebContext`; `serve_result`/`get_result`/`post_result`
  return a cloneable `HttptestResult` snapshot (status,
  body, headers). `httptest_new_request(method, target,
  body)` mirrors Go: query split, `Host: example.com`,
  `RemoteAddr 192.0.2.1:1234`. Assertion helpers:
  `httptest_expect_status/body_contains/header`.
- Server: real loopback HTTP on an ephemeral 127.0.0.1
  port serving on a thread; `url()`, `get(path)`,
  `request(method, path, body, headers)`, `close()`
  (idempotent, joins the thread). One request per
  connection (`Connection: close`, no keep-alive, no TLS
  — Go's `NewTLSServer` has no equivalent yet). Errors:
  4301 bind/listen, 4302 spawn. The serving thread takes
  exclusive ownership of the app through the seam spawn
  (WebApp is not Send — route tables are legacy `string`
  views — but nothing is shared; see the comment in
  `std/httptest.nx`).

## Property, model checking, differential, mutation (item 12)

- `import "std/testing_property.nx";` — tape-based
  property testing: a body draws every choice from a
  `Draw` (seeded xorshift tape) and returns 0 or a
  failure code. Failures shrink over the tape alone
  (ShortLex: ddmin deletion + simplification toward 0)
  accepting only the exact same failure code
  (identity locking), and emit a replay token
  `nixprop1:<seed>:<count>:<draws>`; `prop_replay`
  reproduces the shrunk case exactly. Deterministic
  from seed; bodies must be pure in their draws.
- `import "std/testing_model.nx";` — explicit-state
  model checking (int or string states, BFS/DFS,
  visited set, depth/state bounds) with honest
  verdicts: `PROVED` only on full exhaustion of the
  finite model, `VIOLATED` with a replayable trace,
  `BOUNDED` when a cap cuts exploration, `SAMPLED`
  for random walks (never proof), `UNKNOWN` when
  transitions/invariant are undecidable,
  `GOAL_UNREACHABLE` when exhausted without the goal.
  Test-scale (linear visited scan), not Spin/TLC.
  Also `DeterministicRng` + `SimTrace` for
  deterministic simulation over the item-11 fakes
  (`std/testing_fakes.nx` MemFs/FakeClock/FakeNetwork).
- `tools/diff_fuzz.py` — seeded cross-backend
  differential fuzzing (self/seed frontend, LLVM
  19/17, O0/O2): generated programs must agree on
  stdout + exit code across configs (overflow panic
  101 is a comparable outcome). Campaign scale gates
  (1M fuzz / 100k differential / 50k interpreter) are
  **not met**; runs report exact counts/fractions.
- `tools/mutation_gate.py` — source-level mutation
  gate on a copied target (tree never mutated in
  place): killed/survived/stillborn exact, survivors
  triaged (equivalent vs uncovered), never hidden.

## Error codes

4201 fuzz hex decode, 4202 fuzz unbounded budget, 4203
fuzz corpus directory, 4301 httptest bind/listen, 4302
httptest spawn. Everything else reports through
`TestReport`/`BenchResult`/`FuzzResult` values, never a
panic, except a panic in user test/bench/fuzz code
itself (process death, 0.80 contract).
