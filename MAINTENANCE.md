# Maintenance plan — Nox Bootstrap

## Release discipline (the gates)

Every tranche lands as one version with all gates green before its
zip is produced; nothing merges or ships around a failure.

1. Serial `make test` with exact PASS/skip counts and the LLVM
   backend labelled (documented set: LLVM 17 / 19.1; any other
   backend used is named, never implied). Skips are explicit and
   never counted as passes.
2. `make selfhost-check`: stage2/stage3 compiler objects
   byte-identical.
3. Parity vs the previous version: examples produce identical
   IR/diagnostics, or every diff is the documented break.
4. Upgrade from the previous driver and recovery from its `nxir`
   identical to a clean stage2 (window 0.48+).
5. Zip via `release.py` only after gates pass; extraction-smoke
   from a clean directory; SHA-256 recorded in the report.
6. README "Changes in X", CHANGELOG.md and, for
   breaks, MIGRATION.md updated in the same tranche.

Known false-failure modes on shared hardware: 15s harness timeouts
under contention and a TSan mapping flake in `tests/alloc_race.py`.
Retry serially; report retries honestly rather than skipping.

## Backend and platform support

Documented LLVM: 17 and 19.1. Evidence levels per target
(object/link/execute/native) are tabulated in README.md; a target
is only claimed at the level actually run. Native Windows/macOS
smoke tests remain owed and gate any installer claim. 0.83
prepares the GitHub Actions workflows for that evidence
(`.github/workflows/ci.yml`: Linux x LLVM 19.1/17 required;
Windows/macOS experimental `continue-on-error` native attempts;
`release.yml`: tag-triggered reproducible zip + draft release,
signing only with owner-provisioned secrets) but they have not
run: no public repository exists yet. Owner enable steps and
likely first-run Windows/macOS failures: CONTRIBUTING.md. A
Windows/macOS job becomes a required check only after its first
green native run; until then no native claim is made.

## After the roadmap (ranked remainders at 0.60)

The 0.39 document roadmap (P0/P1/P2, 15 items) completes at 0.60.
Ranked next work, by measured leverage:

1. Length-carrying owned strings — closes the 187x text cliff
   (0.54 measurement) and unblocks JSON/HTTP-class stdlib work.
2. JSON + sockets + HTTP/TLS standard library tier.
3. Native Windows/macOS smoke on real hardware; MSVC link;
   seed-on-Windows full build (open_memstream replaced 0.74;
   realpath/fork/LLVM-Windows remain). Windows ssl/sqlite/
   compression/subprocess seam; macOS SSL/lzma.
4. Variable debug locations; cross-target debug verification.
5. Aggregate coercion lowering for the library ABI (replace
   rejection with correct SysV/Win64/AAPCS64 coercion).
6. Frontend modularization seams (binding/CFG, ownership, IR
   helpers); seed duplication reduction.
7. LLVM 17/19.1 rerun done 0.74 (8,923 PASS 1 skipped both);
   Makefile selection 19.1 -> 17 -> 20.1. Keep re-gating both
   documented backends per release.

## Stable-release blockers (why 0.60 is not 1.0)

No native Windows/macOS evidence; text cliff; no JSON/HTTP/TLS
stdlib tier; trusted-input-only compiler; guard budgets can reject
legitimate large sources; single-maintainer bus factor. A stable
claim requires, at minimum, native smoke on all advertised
platforms, the string model fixed, and a published security
contact (SECURITY.md).

## Mission Phase 6 RC snapshot (0.122.0, local only)

RC/dev label, not Stable: P0 evidence remains open (see
RELEASE-RC.md). Support lifecycle, platform evidence matrix and
CI status: SUPPORT.md. SBOM: SBOM.spdx.json. Provenance:
PROVENANCE.json (unsigned; signing owner-blocked). Security
contact github.com/QWERTZISM/Nox (N60) blocks public release packaging
without the explicit dev-snapshot flag.
