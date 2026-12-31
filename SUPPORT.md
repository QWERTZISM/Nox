# Support lifecycle — Nox

Status: **pre-1.0, first public release 0.122.0 on GitHub
(github.com/QWERTZISM/Nox). No Stable support commitment exists
yet.** Explicitly unsigned + SHA-256 sidecars; support is
owner-only, best-effort, current-minor-only.

## Current policy (in tree)

- Only the current 0.x minor release is supported
  (SECURITY.md). Older snapshots receive no fixes.
- Upgrade/recovery window: drivers/`nxir` from 0.48 onward
  (COMPATIBILITY.md); 0.47-or-earlier needs one fresh C-seed
  build. IR/`nxir` format is internal, no stability promise.
- Minor 0.x bumps may break, with every break in MIGRATION.md
  and the example-parity gate; patch bumps are fixes only.
- Deprecation: note in deprecating release, lint/diagnostic
  warning where detectable, removal no earlier than next minor.
- Security reporting: GitHub private vulnerability reporting
  (SECURITY.md); enablement in repo settings pending confirmation
  at repository creation (N60).

## Platform support matrix (evidence level, not aspiration)

| target | object | link | execute | native |
|---|---|---|---|---|
| x86-64 Linux (LLVM 19.1) | yes | yes | yes | **yes** |
| x86-64 Linux (LLVM 17) | yes | yes | yes | yes (item 28-B gate 158/158 rerun-substituted) |
| AArch64/ARMv7/RISC-V64 Linux | yes | yes | qemu-user | no |
| windows x86-64 | COFF | PE+DLL via mingw | Wine | **no** |
| macos x86-64 / arm64 | Mach-O | ld.lld + authored stub | no | **no** |
| freestanding/baremetal | yes | yes | qemu | no |

A target is claimed only at the level actually run. Native
Windows/macOS smoke gates any installer/Stable claim.

## CI evidence

Workflows exist (`.github/workflows/ci.yml`: Linux LLVM
19.1/17 required, Windows/macOS experimental
continue-on-error; `release.yml`: reproducible zip + draft,
signing only with owner secrets). CI evidence starts with the first public run after the repository
is created; until then N55 stays partial: workflow definitions are
not CI evidence.

## Owner decisions missing

Emergency-fix and advisory process beyond GitHub private
reporting; end-of-support dates; first public CI run. Support owner/window are decided
(owner-only, best-effort, current minor only) and signing is
decided explicitly unsigned + SHA-256 sidecars (N58 stays
partial: no signature exists to verify). Beyond "current 0.x
only, best effort" nothing is promised.
