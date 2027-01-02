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

## 12. Optional packed relative relocations

On Linux x86-64 with a recent glibc deployment target, try
`NOX_PACK_RELOCS=1 ./nxc-self build app.nx -o app -O2`.
The native glibc system link asks for DT_RELR. Use GNU ld 2.38+
and glibc 2.36+ on the machine running the executable. Check
`readelf -d app` for RELR because older linkers can ignore the request.
Leave it unset for older or unknown deployment targets. The default
layout, bundled libc, debug, race and non-Linux links are unchanged.
Section headers remain available to preemption and inspection tools.

`nx compile` includes the mode in the whole-build cache key and bypasses
the per-definition linker while enabled. The `separate_relocation_modes`
lemma models the distinction before hashing. `relocate_groups` proves
that applying the load bias in groups preserves the decoded list.
ELF encoding, decoding, cache implementation and loader compatibility
remain trusted.

On the EPYC VM with GNU ld 2.44, `python3 tests/perf_relocations.py`
tested normal output, a located panic, RELRO, both link paths and cache
separation. Its 128 checked arithmetic statements produced 30,760 bytes
normally and 18,544 bytes packed on the direct path. A print-only
executable grew from 6,104 to 6,176 bytes. Median wall time for launching
the larger program on its successful branch was 0.492 vs 0.483 ms over
300 paired runs. The difference is small relative to startup jitter.

## End-to-end comparison

This separate comparison alternated three self-hosted drivers on the
same Linux x86-64 EPYC 9V45 VM. The baseline was Nox a46c8f5. Nox used
`-O2` with default linking, Sweat 1.3.0 (3a7aed3) used
`--release --no-cache --strip`. Times are medians in milliseconds
including process startup after three warmups and twelve runs on one
pinned virtual CPU. Each output matched an independent reference.

| Workload | Nox before | Nox after | Sweat |
|---|---:|---:|---:|
| 60,000 searches, repeated text | 87.44 | 10.39 | 2.03 |
| 60,000 searches, mixed text | 187.99 | 11.69 | 5.01 |
| 500,000 matching edge pairs | 24.32 | 13.33 | 7.27 |
| 500,000 mismatching edge pairs | 11.55 | 11.62 | 6.48 |
| Prime sieve below 8 million | 12.00 | 9.97 | 8.61 |
| Compile the search program | 53.77 | 73.54 | 4.05 |

The search program now includes CPU dispatch and vector code. Its
default executable grew from 10,280 to 14,384 bytes. Its build got
slower even though the median across nine small program build medians
fell from 46.07 to 44.36 ms. The nine programs were print, modular
recurrence, Fibonacci, GCD, sieve, dot product, edge tests, library
search and manual search. These workloads do not predict general
application performance or builds of larger projects.

## 13. Incremental builds and checked specialization

This work borrows Mach's idea of comparing the results of compiler steps
before scheduling more work. The Nox driver still parses a whole program
for direct builds. The module graph belongs to `nx build --separate`.

1. The launcher keeps validated import headers and caches scanner output
   by scanner digest, module name and source digest. Existing ABI keys cover
   typed interfaces, including generic bodies and inherited interfaces.
   Edits that preserve a stub can reuse callers. Comments retained by the
   scanner still invalidate the interface.
2. Module workers compile in private directories against frozen stubs.
   `NIX_DEF_JOBS=1` selects serial execution. Separate compilation caps
   workers at eight and consumes results in graph order. The direct LLVM
   batch compiler retains its own worker limit.
3. Whole-project hits read and hash the standard library without writing
   a temporary copy. Direct per-definition builds stream normalized IR,
   release driver output and retire the module tables before LLVM runs.
4. The frontend remembers the most recent concrete function by template
   and ordered type arguments. Every call still resolves types and checks
   bounds first. The existing table owns each specialization within the
   compilation. Separate objects keep their original ABI and ownership.
5. For unsigned multiplication by a recognized power of two, compare
   against the shifted unsigned maximum, then shift the value. An overflow
   reaches the original panic site. No bounds check is relaxed.
6. Separate builds can keep an existing archive or a native Linux GCC/BFD
   executable when the ordered object digests, tools, flags, output mode
   and digest match. The native check tracks GCC search directories and
   hashes the linker's traced inputs, including runtime objects. Unknown
   native linkers relink. Use `--rebuild` when replacing a toolchain.
7. The launcher authenticates project stamps, interfaces, module records
   and link records with the existing user key. Unavailable keys disable
   reuse. Failed builds preserve the previous product. Explicit test-only
   `--changed` selections that match nothing fail. Changes unrelated to
   tests can still skip all tests with a message. The driver-only
   `--no-defcache` path has a separate cache identity.

The tests in `tests/perf_units.py` exercise corruption, stale permissions,
private edits, generic changes, failure ordering and nine units at four
worker counts. `tests/perf_specialize.py` checks unsigned widths, traps,
generic reuse and rejection at a repeated call site. Release kits ship
the Python modules for these launcher paths. Separate builds still
require native auxiliary tools, supplied in the Linux kit.

The Coq results in [Performance.v](../formal/rocq/theories/Performance.v)
are local models. `client_invalidation` describes exact client and stub
identity, `ordered_codegen` models ordered consumption and streaming,
`reuse_instance` assumes an existing positive entry, `checked_scale`
proves the integer limit and product, and `verified_relink` assumes
authenticated records, complete inputs and deterministic linking.
They do not verify the scanner, concurrency implementation, filesystem,
compiler, linker or authentication implementation. Use a trusted working
directory and toolchain. Avoid concurrent edits to inputs or outputs
during a build.

### Build measurements

Run `python3 tests/bench_units.py /path/to/built/baseline` from a built
checkout. The Linux x86-64 comparison used LLVM 19.1.7 and baseline
`79f8e86`. Each row alternated the two launchers on separate copies of
`examples/modules33`, discarded one warm-up, then took the median of
11 wall-clock measurements in milliseconds. Every output was executed
and checked outside the timer.

| Workload | Baseline ms | Updated ms |
|---|---:|---:|
| Warm project | 117.26 | 101.10 |
| Warm separate build | 134.82 | 123.99 |
| Forced separate rebuild | 228.54 | 205.17 |
| Private whitespace edit | 153.37 | 136.26 |
| Interface text edit | 260.56 | 229.10 |

For 512 generated functions, Python allocations measured with
`tracemalloc` during unit generation peaked at 1,516,661 bytes before
and 1,005,886 after. The normalized IR streams had the same SHA-256.
This measurement excludes parsing, LLVM and the rest of the process.
The timings are specific to this example and host. Application runtime
and cross-platform speedups were not measured.

## 14. Guarded integer range fills

The compiler recognizes an existing zero-based range whose entire body
is one primitive vector push. A signed 64-bit vector can receive the
loop index or a small nonnegative decimal literal. Signed 32-bit vectors
qualify for zero. The earlier unsigned-byte literal optimization remains.
The approach follows the counted-fill idea in Zev's
[optimizer](https://github.com/zev-lang/zev/blob/1daf65bbb7987d5d5697f78ed9d409f3d10ad064/src/ir_opt/bce/fill.rs).
Nox also handles a nonempty prefix and checks spare space at runtime.

The guard compares the trip count as unsigned against capacity minus
length. A negative signed upper bound fails that guard. On success, the
compiler emits a zero fill or sequential stores and updates the length
once. The original loop remains for growth and is always type checked.
Effects, casts of the induction variable, early exits and arithmetic
expressions stay on the original path. Debug, race, tiny-target and
freestanding modes skip this optimization. There is no reassociation
of reductions or change to checked arithmetic.

The implementation is in [frontend_fill.nx](../bootstrap/frontend_fill.nx).
In [Performance.v](../formal/rocq/theories/Performance.v), range_append
relates repeated appends to the ordered sequence following the prefix.
fill_spare bounds each write and the final length. range_fill_bytes
bounds the byte count for four- and eight-byte elements. These proofs
assume a valid descriptor and a correctly recognized, side-effect-free
body. They do not verify parsing, IR emission or LLVM.

Run the differential tests with `python3 tests/perf_range_fill.py`.
To compare drivers, run
`python3 tests/bench_range_fill.py /path/to/old/nxc-self ./nxc-self`.
Two runs on shared Linux x86-64 with LLVM 19.1.7 compared the locally
built 0.122.2 baseline with this change. Each number is the median of
eight alternating executions after one warmup, in milliseconds. Each
program appends a million items to a one-element vector and sums the
result, thirty times. The harness independently checks every checksum.

| Item | Before, runs 1 / 2 | After, runs 1 / 2 |
|---|---:|---:|
| Index | 22.51 / 29.21 | 17.30 / 18.66 |
| Zero | 28.07 / 36.23 | 15.82 / 18.19 |
| 12345 | 42.43 / 38.61 | 19.40 / 22.19 |
| Mixed arithmetic control | 93.76 / 54.13 | 95.07 / 60.66 |

The control retained its original lowering. Concurrent verification
caused timing noise. All eight original Zev comparison ports produced
unchanged frontend IR, including the arithmetic vector workload. The
speedups apply only to the simpler recognized loops.

## 15. Consolidation checks

Use a clean Linux build with LLVM 19.1, a C compiler and binutils. After
`bash tools/bootstrap-ci.sh /path/to/nxc-linux-x86_64` and
`make -o nxc-self std/host.o std/nx_host.o nx-tools`, run

```sh
python3 tests/abi.py --self-hosted
python3 tests/consolidation.py --rounds 100
bash tools/performance_ci.sh /path/to/nxc-linux-x86_64
```

The timing gate checks the seed against `bootstrap.sha256`. It compiles
the division and vector workloads three times at -O2 and uses 11 paired
executions per workload. Output and exit status must match. A slowdown
over 15% fails when it clears both 1 ms and three combined median absolute
deviations. Binary growth over 10% fails independently. Compile medians
are advisory. A new bootstrap pin changes the reference, so retain the
previous comparison when reviewing a pin update.

The consolidation test also computes each answer independently, compares
two fresh builds byte for byte and checks 256 vector allocations with a
1 MiB peak live heap budget and zero remaining blocks. Four workers share
one compilation cache and deliver to distinct paths. Increase `--rounds`
for a longer run. CI uses eight requests and a final warm replay. These
checks cover selected workloads on one machine. They do not measure
whole-process RSS or guarantee race freedom.

`nx check` keys successful frontend verdicts on the driver digest, tracked
inputs and flags. Test verdicts still include the execution backend.
On a shared Linux x86-64 machine with LLVM 19.1.7, 16 alternating pairs
of checks in a new `nx init` project, each with a fresh cache, measured
232 ms median on the previous launcher and 201 ms on the new launcher.
Both used the same compiler. Warm hits and large projects may differ.

The release script stages kits in a fresh directory, strips debug sections
from copies of the Linux helpers and normalizes archive order, timestamps,
ownership and executable permissions. On the local build the two helpers
together shrank from 481,816 to 300,544 bytes before compression. User
programs retain their requested debug information. Archive identity assumes
identical input bytes, executable flags and compression tooling. Compiler,
SDK and linker differences can still change kit contents.

The [local proofs](../formal/rocq/theories/Performance.v) cover frontend
verdict reuse under complete deterministic inputs and reversibility of a
fresh lexical rename under complete tokenization. The language server
checks declaration ambiguity and collisions within the open document.
Cross-file resolution and nested scope equivalence remain outside that
model. Array debug tests inspect DWARF lengths and run both optimization
levels. They do not promise every optimized variable remains visible.
