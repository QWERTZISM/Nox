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
