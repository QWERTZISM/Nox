# Testing: runner, benchmarks, fuzz, coverage, httptest (0.97)

## The problem

Code that is only ever run by hand regresses silently.
Go services lean on `go test`: subtests, table tests,
parallel tests, benchmarks with allocs/op, fuzzing with a
corpus, coverage profiles and `httptest` for handlers.
Without equivalents, a Nox backend's tests are ad-hoc
`print` programs nobody re-runs.

## Why this feature exists

`import "std/testing.nx";` gives the Go testing surface in
Nox shape: a `TestRunner` you register closure tests with
(no discovery — registration is explicit), benchmarks
that calibrate and report ns/op plus allocs/op, a fuzz
engine with seed corpus, coverage-guided mutation and
delta-debugging minimisation, and line/branch coverage
with a Go-shaped profile that `nx cover` merges against
your sources. `import "std/httptest.nx";` adds the
recorder and loopback server for web handlers.

## What breaks without it

Hand-rolled checks drift from the code, benchmarks
measure the optimiser instead of the work (here the body
returns a checksum sink), fuzz inputs that found a bug
get lost (here they are minimised and persisted to the
corpus), and coverage becomes a guess (here the profile
is merged against a source scan with thresholds that fail
the build).

## Try it

```Nox
import "std/testing.nx";
let runner=TestRunner();
runner.add("TestAdd",closure (t:TestT):void {
    let _a=t.expect_eq_long(1+2,3);
    let _b=testing_subtest(t.clone(),"negative",
        closure (sub:TestT):void {
        let _c=sub.expect_eq_long(-1-2,-3);
    });
});
runner.add("TestSkip",closure (t:TestT):void {
    if !t.skip("demonstrating skip") {return;}
});
let table=TestTable();
table.add("one","1","one");
runner.add_table("TestTable",move table,
    closure (t:TestT,input:String):String {
    return String.from("one");
});
let report=runner.run();
print("exit",report.exit_code());
```

```output
    --- PASS: negative (0.00s)
--- PASS: TestAdd (0.00s)
--- SKIP: TestSkip (0.00s)
    --- PASS: one (0.00s)
--- PASS: TestTable (0.00s)
PASS
ok  	2 passed, 0 failed, 1 skipped

exit 0
```

Benchmarks, fuzzing, coverage and httptest follow the
same register-a-closure shape; the full contract and
labelled limits (no discovery, no Goexit unwinding, no
compiler coverage instrumentation, allocs counted by
allocator interposition on Linux/glibc) are in
TESTING.md in the tree root, with `examples/testing.nx`
exercising all five pillars.

## Exercise

Add a table row that fails, run the suite, and read the
`got …, want …` message. Then register a benchmark for a
function that allocates a `String` per iteration and
confirm `allocs/op` is 1.00; remove the allocation and
watch it drop to 0.00. Finally point the fuzz engine at
a predicate that fails on inputs containing your initials
and check the minimised input is exactly those bytes.

## Common mistake

Expecting `t.fatal` or `t.skip` to unwind like Go. There
is no `runtime.Goexit`: fatal stops further assertions
and returns false, but the rest of the body still runs
unless you return. Write `if !t.require_eq_long(a,b)
{return;}` and the early exit is explicit. The same
applies to panics: a panic in a test kills the process
rather than failing one test, so crash-prone suites
belong in a subprocess.
