# Contributing (0.122.0)

This page summarises how work is done in this tree. The root
documents are the source of truth and are linked, not replaced:
[CONTRIBUTING.md](../../CONTRIBUTING.md) (rules of the tree and
owner steps), [STYLE.md](../../STYLE.md) (style guide),
[SEMANTICS.md](../../SEMANTICS.md) (normative language
behaviour), [LANGUAGE.md](../../LANGUAGE.md) (surface
reference), [BUILDING.md](../../BUILDING.md),
[TESTING.md](../../TESTING.md), and
[MAINTENANCE.md](../../MAINTENANCE.md). There is no public
repository yet; the publish destination is github.com/QWERTZISM/Nox, and
no contribution URL or contact is invented here.

## Rules of the tree

- One coherent tranche at a time, based on the current version,
  earlier trees preserved. Local verification is the gate:
  serial `make test` with exact counts, selfhost
  byte-identical, parity against the previous version, and
  upgrade/recovery checks before any release zip is produced.
- Fixtures first for semantics changes: a failing regression or
  parity test before the fix, in both the Nox frontend and the
  C seed where the seed subset covers the feature (SEMANTICS S9
  enumerates seed divergences; frontend-only features reject
  clearly in the seed).
- Honest labels: state the LLVM backend actually run, the
  evidence level actually reached per target, and every skip.
  Never claim a gate, backend, or execution path that was not
  run. Skips are explicit and never counted as passes.
- New source files carry
  `SPDX-License-Identifier: MIT` (see the root
  `LICENSE`); tests and
  examples are exempt.
- Breaking changes require a [MIGRATION.md](../../MIGRATION.md)
  entry with a fix in the same tranche; new reserved names
  likewise ([COMPATIBILITY.md](../../COMPATIBILITY.md)).
- Secrets are supplied transiently and never committed,
  printed, or stored. No network code in the compiler or
  launcher; package network surface exists only when explicitly
  invoked (see [security](security.md)).

## Style and structure

- A file owns one responsibility and stays under ~1,200 lines
  (machine-checked for shipped source; docs/markdown exempt).
  A function fits on one screen (~60 lines) as a target; longer
  functions extract a named helper. One public entry point per
  module where possible; a split module keeps its public path
  as a facade importing layers in original source order, and
  imports form a chain, never a cycle.
- Naming: types `PascalCase`, functions and variables
  `snake_case`, library free functions carry the module prefix,
  booleans read as predicates, and no abbreviations that need a
  glossary.
- Patterns: RAII/move semantics with scope-bound cleanup (never
  manual `free` in safe code), `Result`/`Option` instead of
  exceptions, table-driven data, explicit state machines, and
  deterministic rendering/output where a hash is the test.
- Error and honesty rules: checked arithmetic traps and never
  wraps silently; code relying on a contract (for example the
  trusted-length primitives) says so at the call site and in
  SEMANTICS.md; a component that cannot do the real thing says
  so in its header — no fake capability.
- Comments: module headers state responsibility, interface,
  and limitations; function comments state what is returned and
  who owns it. `TODO` without an owner/phase is not allowed;
  known debt is listed in the tranche report.
- Format with `nx fmt` (token-preserving, idempotent), and run
  `nx lint` / `nx vet` on changed files. See
  [tooling](tooling.md).

## Gates

- Targeted suites first, then the full gate: `make test`
  (serial), `make selfhost-check` (stage-2/stage-3 compiler
  objects byte-identical), and the docs gate
  `tests/docs_examples.py`, which compiles and runs every `Nox`
  example in `docs/`, checks internal links, and verifies the
  generated reference covers every standard module.
- After changing any `std/` module, regenerate the API
  reference with `python3 tools/gen_reference.py` and commit
  the regenerated pages; do not hand-edit generated
  `docs/reference/api-*.md` pages.
- Report exact pass/fail/skip counts and the backend actually
  run. A labelled failure or skip is a result; hiding one is a
  defect. At 0.122.0 no clean full gate is claimed (see
  [changelog and release](changelog-release.md)).
- Adding a builtin, worked end to end in
  [CONTRIBUTING.md](../../CONTRIBUTING.md): fixture first,
  recognition and type/ownership rules in the frontend, IR
  emission checked with `./nxc-self ir`, rebuild, targeted
  gates plus selfhost, seed mirror or a documented
  frontend-only reject in SEMANTICS S9, and SEMANTICS/LANGUAGE
  updates in the same tranche.
- Rollback is discarding the tranche tree copy and rebuilding
  from the preserved base, never patching a release zip.

## Owner-gated steps (not contributor steps)

Creating the public repository, enabling CI, signing identity,
the security-reporting channel (N60), support owner/window, and
native Windows/macOS smoke hardware are owner decisions. Until
they exist, workflows in `.github/` are prepared definitions,
not CI evidence, and releases stay local, unsigned, and
labelled RC/dev — see [security](security.md) and
[SUPPORT.md](../../SUPPORT.md).
