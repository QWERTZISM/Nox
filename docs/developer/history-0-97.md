# 0.97 — testing (Go parity)

Why: 0.91–0.96 closed the Go backend surface a service
runs on (net/http, context/concurrency, database/sql,
encoding, crypto/tls+ACME, observability); the next
pillar is how that service is verified — `testing`,
benchmarks, fuzzing, coverage and `net/http/httptest`.

How: five pure-Nox modules plus one seam addition.
`std/testing_core.nx` (TestT shared-state handle,
TestRunner, subtests/table/parallel/skip/cleanup/filter/
shuffle/timeout), `std/testing_bench.nx` (BenchB,
Go calibration, ns/op + B/op + allocs/op),
`std/fuzz.nx` (seed corpus, xorshift64 mutation,
coverage feedback, ddmin minimisation, hex corpus
persistence), `std/coverage.nx` (line/branch registry,
Go coverprofile text, lock-guarded default) with
`tools/coverage.py` behind `nx cover` merging profiles
against a lexical source scan, and `std/httptest.nx`
(recorder + loopback server over WebServer dispatch).
Facade `std/testing.nx`; httptest stays a separate
import like Go's package. The seam gains
`nx2_alloc_count`/`nx2_alloc_bytes`: weak
malloc/calloc/realloc/free interposition on Linux/glibc
forwarding via dlsym(RTLD_NEXT) — to libc normally, to
ThreadSanitizer's allocator under --race (forwarding to
__libc_* segfaulted there, measured and fixed);
Windows stubs return -1, labelled unavailable.

Three design constraints shaped the API. No reflection
means no test discovery: registration is explicit. No
forward type references means TestT cannot name the
TestBody closure type that names TestT, so subtests are
free functions `testing_subtest(t, name, body)` returning
bool. And checked arithmetic has no wrapping multiply,
so the fuzz RNG is shift/xor xorshift64 and the corpus
hash is masked 32-bit FNV-1a. Coverage has no compiler
instrumentation: points are explicit cover_line/
cover_branch calls, and the denominator comes from the
nx cover source scan — labelled, with thresholds.
WebApp is not Send (legacy string route tables), so the
httptest server thread takes exclusive ownership through
the seam spawn, documented in the module.

Proof: `tests/testing.py` (110 checks) — runner
pass/fail/skip/fatal/subtest/table/parallel/cleanup
LIFO/filter/shuffle/timeout/tempdir/setenv, benchmark
calibration lines with measured allocs/op, fuzz failure
found from dictionary mutation and minimised to the
exact bytes, coverage-feedback corpus growth, corpus
persistence round-trip, coverage percentages/profile
format, `nx cover` report/threshold/JSON, httptest
recorder param/echo/404 and live loopback GET/POST/
close. Heap audit clean. Handbook ch33, TESTING.md,
reference regenerated. Not stable/1.0.
