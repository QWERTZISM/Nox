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

## 4. Scan eight decimal bytes at a time

Bytes.is_ascii_digit checks eight bytes per full iteration using ordinary
unsigned 64-bit operations. First every upper nibble must be 3. Adding
six per byte then preserves that nibble exactly for ASCII 0 through 9.
The decimal_lane and decimal_no_carry lemmas establish the per-byte test
and absence of cross-byte carry given that first check. The code still
reads individual bounded vector elements and handles the tail scalarly.
An empty buffer returns false as before. This path needs no ISA extension.

In 12 alternating runs of the digit workload in tests/perf_workloads.py
(1,500 passes over 65,536 digits with a changing final byte), the local
Linux x86-64 median fell from 29.32 to 19.76 ms. Inputs that fail at
the first byte can do more work. No general speedup is implied.

Run `python3 tests/perf_digit.py` from the source root.

The broader item13b suite had identical output before and after this
change on the review host. All 547 differential cases and 800 property
cases ran. The legacy hello executable size assertion still fails
(6,104 bytes here versus 6,120 expected). Its threshold is unchanged.

## 5. Verify cache hits while staging the output

The nx compile launcher now computes the source digest during the copy,
saving one pass over the cache entry. It validates the existing authenticated
stamp as before, then checks both the source stream and the staged file
before renaming. Failed writes leave an existing destination untouched.
The cache key, dependencies, and per-definition reuse rules are unchanged.

The delivery_publish lemma models the decision to publish given reported
digests. It does not establish filesystem atomicity or verify the runtime
implementation. Regression tests cover short writes, corruption, cleanup
and retention of previous output. In a local 12-run alternating trial,
delivery of a 16 MiB artifact from the warm filesystem cache took a
median 22.95 ms before and 20.53 ms after. This excludes the rest of
compilation. Small artifacts can be dominated by launcher startup.

Run `python3 tests/perf_cachetest.py` from the source root.

## 6. Reject impossible substring matches by their final byte

find_text still returns the first byte offset, zero for an empty needle,
and −1 for a miss. It reads each operand length once and uses text_byte
with that exact length. Candidate windows end at or before the haystack
length. For a needle with a repeated initial byte and a different final
byte, the final comparison can reject a window before walking its common
prefix. Single-byte search uses the same anchor. Other needles keep their
forward scan. This avoids paying for an unselective last byte on ordinary
misses. Worst-case complexity remains O(nm).

The anchored_match theorem splits a full window equality into the last
byte and the prefix. The executable oracle compares byte positions with
Python, including overlaps and multibyte characters. In 12 alternating
Linux x86-64 trials (2,000 searches of 4,096 a bytes followed by b),
the median for aaaaab fell from 20.03 to 4.03 ms. For xyza it went from
6.76 to 5.59 ms, for b from 4.76 to 3.81 ms, and for an immediate aaaa
match from 0.61 to 0.64 ms. These include process startup. The latter
difference is small compared with ordinary timing variation. Run
python3 tests/perf_workloads.py for all four input patterns.

Run `python3 tests/perf_search.py` from the source root.

## Scope and next measurements

These six changes cover specific hot paths. They introduce no language
features. There is no new whole-program range or escape analysis, automatic
SIMD pass, loop fusion, parallel compiler, or incremental linker here.
Before broadening the scope, profile actual workloads and compare panic
locations, side effects and emitted code with the reference implementation.
The Coq results concern the stated local models. Run
`bash formal/rocq/assurance.sh` with the pinned toolchain to check them.
No historical benchmark or public release number is updated by this work.

## 7. Vectorized substring candidates

The legacy byte search in `std/strings.nx` compares both endpoints of
16 or 32 windows at once. Each set bit is verified in order before
returning a byte offset. On non-x86-64 targets and for the tail, the
same endpoint test runs one position at a time. AVX2 requires the
existing CPU and OS feature probe. One new unsafe block borrows the
string address for unaligned, read-only loads. The `endpoint_lanes`
lemma proves the window bounds and endpoint decomposition. Assembly,
CPU detection and the mapping from mask bits to lanes remain trusted.

Run `python3 tests/perf_search.py` for byte-offset checks at both
optimization levels, including restricted SSE2 and scalar dispatch.
On a Linux x86-64 EPYC 9V45 VM, 12 alternating runs of 60,000 late
matches in about 4 KiB dropped from 95.1 to 11.4 ms on repeated text
and 207.8 to 13.0 ms on mixed ASCII. Each pair of queries used
`aaaaab` and `aaaab` on 4096 a's followed by b, or `market` and
`puzzle` at the end of seeded lowercase text. These are local medians
including startup, with the previous main as baseline.

## 8. Compare whole prefix and suffix blocks

`str_startswith` and `str_endswith` use `text_edge_matches`. It computes
both lengths and the offset internally. A first-byte mismatch avoids
the wide comparison. The one new unsafe block reads two complete
16-byte blocks with unaligned SSE2 loads on x86-64. Other targets
and tails use the checked scalar path. The `edge_chunk` lemma covers
the bounds and the split into a block and remainder. Instruction
semantics and live string addresses are trusted.

`python3 tests/perf_edges.py` checks byte boundaries and mismatches.
On the same EPYC VM, 500,000 pairs of matching 32-byte edges over
2,048 a's took 24.6 ms before and 13.6 ms after. With a leading b
in each pattern the medians were 11.1 and 11.2 ms. These local
12-run medians include process startup. Short matches still use
scalar comparisons.

## 9. Backend initialization and native linking

The backend registers each LLVM target family once under the existing
load lock. The `register_once` model proves idempotence and preservation
of other families. It assumes the registration calls succeed and are
serialized. LLVM consumes the wrapper around live NUL-terminated IR.
All callers retain that buffer through code generation. The direct
Linux link starts ld.bfd with `posix_spawnp`, preserving the wait and
cc fallback. Buffer lifetimes, OS and LLVM behavior are trusted.

Run `make ir-object && python3 tests/perf_link.py` with the matching
driver. It compares single and batched compilations and exercises the
fallback by making the direct linker fail. On this Debian host, direct
and cc links already had different ELF layouts. Each path reproduced
its own earlier bytes. With identical frontend objects and 24 paired
optimized builds, Linux EPYC median times in ms changed from 22.08 to
21.94 for print, 41.06 to 40.23 for integer arithmetic, 72.22 to
69.75 for byte search and 120.09 to 118.26 for edges. The differences
are small relative to host variation. A fresh process still loads LLVM.

## 10. Bulk byte vector initialization

The compiler recognizes a zero-based range whose entire body appends
one constant unsigned byte to a primitive vector. For a nonnegative
count that fits the remaining capacity, one LLVM memset fills the
spare bytes and the length changes once. The original growth loop
remains available and is always typechecked. Debug, race, tiny and
freestanding modes retain the loop. Expressions with side effects,
nonzero starts and out-of-range casts are excluded.

The `fill_pushes` and `fill_spare` lemmas connect repeated appends to
list repetition and bound each write. The lowering trusts the existing
vector descriptor invariant, the token recognizer and LLVM memset.
Run `python3 tests/perf_fill.py` to compare length and byte contents
with Python, including growth, negative bounds and observable effects.
On the EPYC VM an 8-million-byte prime sieve that pushes a literal
1 into a reserved vector fell from 11.5 to 9.7 ms across 12 paired
runs, including initialization and counting.

## 11. Constant integer division and remainder

`bootstrap/frontend_division.nx` handles divisors 1 and signed -1,
and positive powers of two recognized by the existing small-literal
decoder for unsigned integers. Operands are already evaluated and
checked by `lower_binary`. It keeps the minimum / -1 and minimum % -1
overflow traps. Signed division by other powers of two retains truncation
towards zero. The `unsigned_pow2_ops` and `signed_unit_ops` lemmas prove
the integer identities. Width validation and LLVM lowering are trusted.

Run `python3 tests/perf_constants.py` for 250 64-bit cases, four narrow results per optimization
level, IR checks, and both signed overflow cases. In a 12-million-step
loop summing i / -1, 16 alternating EPYC runs at -O0 went from 22.2
to 17.5 ms. At -O2 LLVM already produced identical executables. A
second loop summing unsigned i % 64 and i / 256 produced byte-identical
executables at both levels. No general release-mode speedup is claimed.
