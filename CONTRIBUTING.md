# Contributing to Nox

## Every commit must stand on its own

These rules apply equally to people and AI agents, including documentation
and maintenance changes. Submit a pull request. Each commit must satisfy
the [Nox Zen](README.md#nox-zen) and pass review independently. A later
fix cannot excuse an unsafe intermediate commit. Rework it before review.

1. Explain the intended behavior, affected Zen principles and tradeoffs.
   Follow [SEMANTICS.md](SEMANTICS.md) and [COMPATIBILITY.md](COMPATIBILITY.md).
2. Protect correct results. Reject silent miscompilation, hidden special
   cases, incorrect output and suppressed errors. For behavioral changes,
   start with a failing regression, include boundary and invalid inputs,
   and compare actual results with an independently justified expectation.
3. Reject backdoors, hidden access, undisclosed network or filesystem
   effects, data leaks and attempts to bypass checks. Review dependencies,
   generated code, installers and CI permissions. Never weaken a test,
   proof or expected result to hide a failure. Report vulnerabilities
   privately under [SECURITY.md](SECURITY.md).
4. Require an independent human reviewer to inspect the diff, proof scope,
   security impact and evidence before merge. Disclose AI assistance.
   Follow the [Code of Conduct](CODE_OF_CONDUCT.md).

## Formal verification for every commit

Use [pinned Coq 8.18.0](formal/rocq/PROVISIONING.md) in a clean checkout
of **each commit**, including documentation changes. Run

```sh
bash formal/rocq/assurance.sh
```

Only exit code 0 passes. Missing tools, skipped checks, timeouts and
failures block acceptance. Do not introduce admitted proofs, unchecked
axioms or weaker specifications. For a changed behavior, identify the
property, link its theorem to the implementation and extend the model and
proof when coverage is missing. If the property cannot yet be verified,
keep the change in draft. For nonbehavioral changes, explain why the
proof obligations are unchanged and still run the gate.

Record each commit SHA, Zen rationale, proof names and assumptions,
commands, results, regression evidence and remaining risks in the PR.
Recheck rewritten commits and the final merge result. Review changes to
the verifier itself against the trusted base branch.

The [assurance suite](formal/rocq/ASSURANCE.md) checks selected models
and proofs. Passing it cannot establish that an arbitrary implementation
matches the model or contains no backdoor. Security review and implementation
tests remain mandatory.

## Development and release checks

See [GITHUB.md](GITHUB.md) for the self-hosted build and
[verification snapshot](docs/verification/SNAPSHOT.md) for known gaps.
Keep release checks separate from the per-commit proof requirement.

- One coherent tranche at a time, based on the current version,
  earlier trees preserved. Local verification is the gate: serial
  `make test` green with exact counts, selfhost byte-identical,
  parity vs the previous version, upgrade/recovery identical —
  before any release zip is produced (MAINTENANCE.md).
- Add a failing fixture before changing semantics. Check both accepted and rejected inputs.

- Honest labels: state the LLVM backend actually run, the evidence
  level actually reached per target, and every skip. Never claim a
  gate, backend or execution path that was not run.
- New source files carry `SPDX-License-Identifier: MIT`
  (see LICENSE). Core sources
  (`bootstrap/`, `std/`, `tools/`, launcher, `projects/`)
  already do; tests and examples are exempt.
- Breaking changes require a MIGRATION.md entry with a fix in the
  same tranche; new reserved names likewise (COMPATIBILITY.md).
- Secrets are supplied transiently and never committed, printed or
  stored. No network code in the compiler or launcher.

Use [GitHub Actions](.github/workflows/selfhost.yml) for platform checks.
Only maintainers may authorize publication.

## Worked walkthrough: adding a builtin (Phase 4, N70)

Executed end-to-end in a scratch copy (sample: `wrapping_abs`);
the change was rolled back by discarding the scratch tree.
Use this recipe for a real tranche:

1. Fixture first: a `.nx` program exercising the builtin plus a
   bad-input case, in the matching `tests/*.py` suite.
2. Recognition + type/ownership rules: builtin dispatch lives
   in `bootstrap/frontend_expr.nx` (`primary_identifier` and
   the per-family `*_expr` functions, e.g. `wrapping_expr`).
   Unary builtins have TWO arity sites in `wrapping_expr`
   (argument parsing and operand typing) — update both.
3. IR emission: same function, via `line(...)`/`fresh(...)`;
   check with `./nxc-self ir fixture.nx`.
4. Rebuild with [GITHUB.md](GITHUB.md), run the regression on the
   self-hosted compiler and compare generated IR and execution results.
5. Update the semantics, language reference and formal model. Run the
   proof suite and record the evidence before requesting review.

## Licence

Nox is MIT licensed (see LICENSE, copyright Qwert / zeroexlive).
By contributing you agree your contribution is provided under the
MIT licence. New source files carry
`SPDX-License-Identifier: MIT`. Third-party components keep their
own licences (NOTICE); do not copy code whose licence is
incompatible or unrecorded, and record provenance for adapted work.

## Rules for AI agents

AI agents are welcome contributors under the same gates as humans,
plus these rules. Start from AGENTS.md and docs/ai/README.md.

- **Disclosure**: state in the commit/PR description that the change
  was AI-authored or AI-assisted, and which parts a human reviewed.
  Never present AI output as human-written.
- **No invented syntax or APIs**: compile-verify every code sample
  with the real driver and paste real output, or label it unchecked.
  Check stdlib names against docs/reference/ before use.
- **Evidence over claims**: exact pass/fail/skip counts, hashes,
  LLVM version and load labels for every gate or benchmark you cite.
  State what was not run. Never claim Stable, a verified compiler,
  or native Windows/macOS execution without that evidence.
- **Never weaken tests**: no deleted assertions, loosened thresholds
  or rerun substitution to reach green. Fix root cause, add a
  regression test, rerun the whole affected gate.
- **Proof requirements**: semantics changes update SEMANTICS.md,
  frontend regression tests, and the Rocq
  traceability row; unsafe/FFI additions are documented, counted
  and differential-tested; security fixes get a regression test
  without publishing exploitable detail for unfixed issues.
- **Scope discipline**: one coherent change per commit, based on
  current main; no drive-by renames (nx/.nx/std:nx are fixed), no
  scope expansion beyond the assigned task, no push/merge/publish
  without the owner's explicit approval for a named destination.
- **Secrets and data**: credentials transient only, never committed,
  printed or stored; send only public data to external services
  (e.g. OSV package names) and only with owner approval.
- **Review**: AI-authored changes need the same review as human
  ones; the submitting human/agent is responsible for every line,
  including licence provenance of generated code.
