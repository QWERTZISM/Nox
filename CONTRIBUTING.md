# Contributing to Nox Bootstrap

Read AGENTS.md for contributor guidance, STRUCTURE.md for the repository map,
and docs/verification/SNAPSHOT.md for current checks.
SEMANTICS.md is normative for language behaviour; LANGUAGE.md is
the surface reference; COMPATIBILITY.md states what may break.
Participation is governed by CODE_OF_CONDUCT.md (enforcement
contact github.com/QWERTZISM/Nox). Release/publish state and the remaining
owner decisions live in PUBLISH-CHECKLIST.md: this tree is
0.122.0, not Stable, with no public repository or publish
destination yet — do not push or publish anything without the
owner's explicit approval for a named destination.

Rules of the tree:

- One coherent tranche at a time, based on the current version,
  earlier trees preserved. Local verification is the gate: serial
  `make test` green with exact counts, selfhost byte-identical,
  parity vs the previous version, upgrade/recovery identical —
  before any release zip is produced (MAINTENANCE.md).
- Fixtures first for semantics changes: a failing regression or
  parity test before the fix, in both the Nox frontend and the C
  seed where the seed subset covers the feature (SEMANTICS S9
  enumerates seed divergences).
- Honest labels: state the LLVM backend actually run, the evidence
  level actually reached per target, and every skip. Never claim a
  gate, backend or execution path that was not run.
- New source files carry `SPDX-License-Identifier: MIT`
  (see LICENSE). Core sources
  (`bootstrap/`, `std/`, `src/`, `tools/`, launcher, `projects/`)
  already do; tests and examples are exempt.
- Breaking changes require a MIGRATION.md entry with a fix in the
  same tranche; new reserved names likewise (COMPATIBILITY.md).
- Secrets are supplied transiently and never committed, printed or
  stored. No network code in the compiler or launcher.

## Enable GitHub Actions (owner steps, 0.83 CI prep)

The workflows in `.github/workflows/` are prepared but have never
run: this tree has no public repository yet. Native Windows/macOS
execution is owed; the Windows/macOS CI jobs are experimental
attempts, not evidence. To enable, the owner must:

1. **Create the repository** on GitHub (name/visibility are the
   owner's choice; the README deliberately carries no badge URLs
   until a real repository and CI run exist). Do not enable a
   public registry/domain claim by accident: SECURITY.md contact
   and PACKAGES.md registry domain are still github.com/QWERTZISM/Nox.
2. **Push this tree** as the initial commit on `main`, including
   `.github/` (verify `.github/workflows/ci.yml` and
   `release.yml` are in the pushed tree; some archive tools drop
   dot-directories). No secrets, tokens or private keys in the
   push — check `git status` / the file list before pushing.
3. **Enable Actions**: repository Settings → Actions → General →
   allow actions (GitHub-owned + the pinned third-party actions
   used: `msys2/setup-msys2`, `ilammy/msvc-dev-cmd`). Set workflow
   permissions to read-only by default; `release.yml` requests
   `contents: write` itself for the draft release. Verify the
   pinned action versions still exist at enable time (Dependabot
   is configured in `.github/dependabot.yml` to propose bumps;
   review them, never auto-merge).
4. **First run**: push to `main` or use Actions → CI → Run
   workflow. Expect the two Linux jobs (LLVM 19.1, LLVM 17) to be
   the real gate: apt.llvm.org install, serial `make test`,
   `make selfhost-check`, artifacts + `SHA256SUMS.txt`. The full
   suite is long; the job timeout is 120 minutes. Compare PASS /
   skipped counts with the local gate for the same version and
   investigate any delta (missing qemu/wine/mingw tools change
   skip counts; skips are labelled, never passes).
5. **Branch protection** (after the first green Linux run):
   Settings → Branches → protect `main`: require a pull request,
   require status checks `linux / LLVM 19.1` and `linux / LLVM 17`,
   require branches up to date, block force-pushes. Do **not**
   require the Windows/macOS jobs yet: they are
   `continue-on-error: true` experimental native attempts. When a
   Windows or macOS job first goes green on a real runner, remove
   its `continue-on-error`, update the honest-status comments in
   `ci.yml`/README/MAINTENANCE, and only then add it as a required
   check.
6. **Signing (owner decision recorded)**: the first release
   (0.122.0) is explicitly **unsigned** with SHA-256 sidecars —
   no signing key is required and no artifact may be labelled
   signed. If a later release adopts signing, create an offline
   release GPG key, add `RELEASE_SIGNING_KEY` /
   `RELEASE_SIGNING_PASSPHRASE` as Actions secrets, and publish
   the public key fingerprint in SECURITY.md/README at the same
   time. Never commit a private key to the tree.
7. **First release**: only after PUBLISH-CHECKLIST.md is
   complete and the owner approves publishing to the named
   destination. Tag `v<version>` matching `VERSION` in `nx`
   (first release: `v0.122.0`, after the version sweep from
   `0.122.0`), push the tag, watch `release.yml`, then review
   the **draft** release (zip + `.sha256` sidecar, unsigned) and
   publish it manually. Add README badges only after the first
   real CI run exists.

### Known likely first-run failures (Windows/macOS)

These jobs have never executed natively; expect red-but-labelled
(`continue-on-error`) first runs. Likely causes, in order:

- **Windows**: Makefile assumes a POSIX shell and `ldconfig`-based
  LLVM selection; seed/driver POSIX assumptions (`realpath`,
  `fork`, `/usr/bin/cc` launcher paths); LLVM-for-Windows link of
  the C seed unproven (Chocolatey LLVM layout vs `-lLLVM`);
  MSYS2 path translation; `install.ps1` smoke skipped because no
  `nxc-self.exe` was built. Evidence so far is Wine execution of
  PE/DLL corpora only (`tests/platforms.py`), not native Windows.
- **macOS**: Makefile `ldconfig` LLVM selection (overridden via
  Homebrew LLVM in the workflow, unproven); Linux-only seams
  (epoll reactor; ssl/lzma labelled ENOSYS); Xcode SDK/clang vs
  GNU-assuming build flags; case-insensitive filesystem; arm64
  (macos-14) vs x86-64 assumptions in asm/seams. Evidence so far
  is Mach-O link against an authored `libSystem.tbd` stub on
  Linux, not Apple SDK execution.
- **Both**: action version pins that have aged, runner image
  changes (windows-2022 / macos-14 labels), and tool-version
  drift. Fix forward in small tranches; do not weaken the Linux
  gate or relabel a failed native job as a pass.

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
4. Build: `make nxc-hybrid nxc-self` (serial, ~1-2 min).
   Targeted gates before full `make test`:
   `python3 tests/phase4_tooling.py`,
   `python3 tests/tooling.py`, `make selfhost-check`.
5. Seed mirror in `src/` or document the frontend-only reject
   in SEMANTICS.md S9; update SEMANTICS.md/LANGUAGE.md and
   regenerate reference docs if std/ changed
   (`python3 tools/gen_reference.py`).
6. Rollback: keep the previous tree/driver; a tranche is
   reverted by discarding its tree copy and rebuilding from
   the preserved base (`make nxc-self`), never by patching
   a release zip. Recovery from a previous `nxir` is the
   `make standalone` path.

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
  tests in frontend and seed where covered, and the Rocq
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
