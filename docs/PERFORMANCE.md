# Nox performance work

Keep syntax, APIs, checked arithmetic, evaluation order and observable results stable.
Use a matching self-hosted driver in the source root. Run
`python3 tests/perf_parity.py` after the [bootstrap](../GITHUB.md).
Timing is advisory. Compare repeated runs on the same host and compiler.
A proof about a model does not replace an execution check.

## 1. Baseline and acceptance tests

Nox already has loop bounds proofs in `bootstrap/frontend_bounds.nx`,
checked arithmetic in `frontend_core.nx` and `frontend_types.nx`, SWAR
case mapping in `std/string.nx`, whole-build caching in `nx` and
per-definition reuse in `tools/tooling/defcache.py`. LLVM handles
target-specific optimization. Measure before adding another pass.

The GitHub bootstrap job now changes an imported constant while holding
the caller fixed. For each version it compares the driver against cold
and warm whole-build artifacts byte for byte, checking the resulting
program against Python arithmetic. The test explicitly disables the
separate definition cache, whose object partitioning can change layout.
A second fixture searches a repetitive 4,097-byte string 200 times and
checks its sum against Python byte positions. The direct build and search
measure separate workloads from the warm cache fixture.

Reference on Linux x86-64, LLVM 19.1.7, before changes (one local run)
was 49.6 ms for a direct search build, 35.6–38.0 ms for warm arithmetic
builds and 2.49 ms for search including process startup. No timing threshold
is a correctness criterion. For transformations, retain guards outside
the proven domain, document assumptions and add differential cases.

## 2. Division and remainder guard elimination

For signed 64-bit division and remainder, a numerator accepted by
`const_small` lies between −2³¹ and 2³¹. It cannot be the minimum i64.
`lower_binary` now omits the minimum/-1 branch in this case. It keeps the
dynamic zero check. Other widths and dynamic numerators take the existing
path. The proof `small_numerator_guard` in
[Performance.v](../formal/rocq/theories/Performance.v) assumes a correctly
decoded operand in that interval. It proves guard equivalence, without
assuming anything about the divisor. Run `python3 tests/perf_division.py`
to compare emitted guards, results and panic reasons. This saves two
comparisons, a Boolean operation and a branch in frontend IR per eligible
operation. LLVM can already fold these, so native timing gains are unknown.

## 3. Borrow input for prefix and suffix checks

The legacy str_startswith and str_endswith functions now read the
original string directly. They previously built a temporary owned String.
The suffix comparison uses text_byte with the lengths of the two exact
operands. The size check ensures that every suffix offset lies in range.
The borrow_edges lemma assumes the previous copy preserved bytes. It
equates prefix and suffix observations on that copy and the original.
The executable test checks results against Python and inspects both
wrapper bodies for the eliminated allocation path.

Run python3 tests/perf_workloads.py for the timing fixture. A local
alternating comparison on Linux x86-64 (12 runs per version, median)
took 11.96 ms before and 3.79 ms after for 100,000 pairs of checks on
2,048 bytes. Timings include process startup and vary by machine.

Run `python3 tests/perf_edges.py` from the source root.
