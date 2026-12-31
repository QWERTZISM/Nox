> Historical summary. See [snapshot checks](SNAPSHOT.md) for current evidence and missing records.

<!-- SPDX-License-Identifier: MIT -->
# Nox 0.122.0 — audit, formal verification and verification report

Consolidated report for the first public release. Index of the
underlying evidence: [README.md](README.md). Original records were referenced under
`../../evidence/` (original unavailable) and
[`../../formal/rocq/`](../../formal/rocq/).

**Honest boundary, first:** Nox 0.122.0 is audited and verified
within the scope below. It is **not Stable/1.0** and **not a fully
verified compiler**. LLVM, the C seed/bridge, the runtime and the
frontend outside the proved fragments remain trusted. Native
Windows and macOS execution are owed and excluded from release
claims. Licence: MIT.

## Methods

- Item 28 full audit: 1,854-row denominator across compiler, all 306
  stdlib modules, tools, targets, docs claims, unsafe sites and
  evidence; per-module library audit; compiler/syntax/checker/
  codegen/runtime/cache audit; tools/targets audit; Rocq expansion;
  security audit with the Cloudflare security-audit skill
  (477 files / 48 units, findings independently confirmed).
- Item 29 pre-publish closure: rename to Nox (branding only),
  campaign scale gates, needs-validation findings resolved, OSV
  scan, module-private visibility and checkpoint contract
  implemented and proved, traceability open clauses closed, and one
  single clean full gate per LLVM with no rerun substitution on a
  serialised quiet host.

## Exact results

| Evidence | Result |
|---|---|
| Clean gate LLVM 19.1.1 | **169/169 suites, 93,907 pass / 0 fail / 16 skip** |
| Clean gate LLVM 17.0.6 | **169/169 suites, 93,940 pass / 0 fail / 14 skip** |
| Self-hosting | stage2/stage3 byte-identical, both LLVMs; hello 6,120 B |
| Rocq (Coq 8.18) | **983/983 declarations closed** (583 theorems + 261 lemmas + 135 examples + 4 corollaries), 0 admitted, 0 axioms, assurance ALL PASS, VM cross-check 321/321 |
| Traceability | 69 clauses: 7 proved-subset / 39 partial / 14 test-only / 9 trusted / **0 open** |
| Fuzzing | **1,000,000 inputs** both frontends (2,000,000 checks), 0 crashes, 0 hangs; mismatches classified (deep-nesting limit, grammar cases), fixes landed |
| Differential | **100,000 programs** IR-compared + 5,000 × 2 executed, **0 mismatches** |
| Reference model | 50,000 evaluated, 2,500 executed exact (subset labelled) |
| Library audit | 306/306 modules smoke-checked, API pages 306/306, oracle checks vs CPython/FIPS/NIST/RFC/SQLite |
| Unsafe/FFI audit | 1,567 sites (900 blocks / 42 impls / 625 externs); demonstrated safe-code holes fixed with regressions; channel type confusion fixed, checkpoint contained and labelled |
| Security audit | 7 confirmed findings fixed in item 28; 4 needs-validation resolved in item 29 (2 confirmed+fixed: static-file symlink escape, JWT expiry/audience; checkpoint runtime-tested; CI actions SHA-pinned); secrets scan 0 hits |
| OSV dependency scan | 10 shipped runtime/system libraries: **0 known vulnerabilities** at queried Ubuntu versions; build-host gcc/python findings are unshipped host tools; dynamically-linked/unpinned caveat applies |
| Sanitizers | ASan/UBSan clean on seed and driver; TSan select hang root-caused (fiber switching) and fixed, deliberate-race control still reported |
| Mission criteria (71) | 40 verified / 26 partial / 2 prior pass / 1 failed (N60 security channel, pending GitHub private-reporting enablement) / 2 insufficient |

## Trusted base

LLVM backend, C seed and bridge, host runtime seams, linker, glibc
and linked system libraries (OpenSSL, SQLite, zlib, …), Coq kernel,
and Python test harnesses. Enumerated in
[../../formal/rocq/TRUSTED_BASE.md](../../formal/rocq/TRUSTED_BASE.md).
Proofs cover modelled subsets, checker/cache/codegen/target
contracts and translation-validation paths; they do not cover every
stdlib module or all ~210 Nui component kinds component-by-component
(Nui is audited and tested, including colour/date/number/UTF-8 fixes).

## Limitations carried into the release

Payload enums absent; LSP rename scope-blind, cross-file absent;
DWARF column hardcoded 1; warm-compile floor above Blood's;
named performance gaps (search, sha256, sieve, hash shapes);
Blood matrix partial/missing rows remain roadmap, not claims;
embedded sizes worse than C; GPU software correctness only, no
vendor performance claim; unsigned release with SHA-256 sidecars;
support owner-only, best-effort, current minor.

## Reproduce

```sh
./nxc-self --version
make selfhost-check
make test                              # 169 suites, exact counts
bash formal/rocq/assurance.sh          # 983/983, ALL PASS
python3 tests/structure.py             # 53 checks
```
