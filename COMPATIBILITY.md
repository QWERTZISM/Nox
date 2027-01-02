# Compatibility policy — Nox Bootstrap

Applies from 0.60.0-dev. Nox is pre-1.0: this policy states what is
promised today, not what a future 1.0 will promise.

## Versioning

Versions are `0.MINOR.PATCH` during the bootstrap line. Each minor
release is one landed tranche with its own gates and release notes
(README "Changes in X", CHANGELOG.md). Within 0.x:

- **Minor bumps may break** language, package format or tooling
  behaviour, but every break is enumerated in MIGRATION.md with a
  fix, and the parity gate (previous version's examples produce
  identical IR/diagnostics, or the diff is the documented break)
  must pass before release.
- **Patch bumps** are fixes only: no intended accept/reject change
  except rejecting programs that previously miscompiled silently.
- The `compiler = "..."` constraint in `nix.toml` uses the same
  constraint language as dependencies (`*`, exact, `^` with 0.x
  narrowing, `~`, comparisons, compound ranges) and is checked on
  every `nx` command, so a package states the compiler window it
  was verified against.

## Upgrade window

Upgrading the compiler from an existing driver (`make upgrade
SEED=...`) and standalone recovery from a previous `nxir` are
supported from **0.48 onward** and verified identical to a clean
stage2 at every release. The 0.47→0.48 break is permanent and
documented in MIGRATION.md; build 0.48+ fresh from the C seed once
if you are on 0.47 or earlier. (Recovery from a genuine 0.55 `nxir`
is impossible: that zip dropped `nxir.nx`, restored in 0.56.)

## What is not stable

- **IR text and `nxir` format** are internal: no stability guarantee
  across versions; regenerate from source.
- **Lock format** is versioned (currently format 2). A future format
  bump must reject older locks with a located diagnostic and a
  migration path (`nx lock` regenerates), as format 2 did for
  format 1.
- **Diagnostics wording** may change; diagnostic locations and
  accept/reject verdicts are the contract, not message text.
- **Guard budgets and caps** (source size, bindings per body, …)
  may move; raising them is not a break, lowering them is and must
  be documented as one.
- **Library ABI**: `mini_<name>` exports follow the target C ABI for
  the FFI-safe shapes in SEMANTICS S7.1a/S7.1b. Shapes outside that
  set are rejected in library mode; widening the set is compatible,
  narrowing it is a break.

## C ABI regression gate

The 0.122.x baseline for supported S7.1a/S7.1b exports is the target C
calling convention, including symbol names, field offsets, signedness,
alignment, argument passing and return values. Within a patch line, an
existing C caller must work against a replacement library built from the
same source for the same target and ABI flags. Keep the corresponding C
callers and expected results in [tests/abi.py](tests/abi.py).

Run `python3 tests/abi.py --self-hosted` after rebuilding the driver.
CI executes C and Nox calls in both directions on Linux x86-64, including
aggregate arguments, callbacks, negative declarations and optimized builds.
Record cross-target object checks separately from execution. The default
`python3 tests/abi.py` also exercises the historical external frontend.

For an incompatible change, retain the previous entry point through the
patch line. Document the replacement signature and migration in
`MIGRATION.md` before a minor release. Rebuild consumers and libraries
together when changing compiler internals or targets. Roll back using the
previous kit and matching objects. Internal Nox layouts, compiler caches
and intermediate objects have no cross-version stability guarantee.

## Reserved names

Defining any of these is rejected by both compilers:
`text_byte`, `text_part`, `text_join` (trusted-length primitives,
0.48) and `storage_remove`, `shift_remove`, `swap` (collection
storage intrinsics, 0.53). New reserved names are a breaking change
and must be listed here and in MIGRATION.md in the release that adds
them. Lint rule L005 warns on near-miss spellings.

## Deprecation

A feature is deprecated by: (1) a note in the release that deprecates
it, (2) a lint or diagnostic warning where mechanically detectable,
(3) removal no earlier than the next minor release, with a
MIGRATION.md entry. Silent removal is a release-blocking bug.
