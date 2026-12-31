# 0.83 — Native CI prep

State-of-the-art queue item: native CI prep. Workflows prepared
locally, **not yet run** — no public repository exists yet
(owner-to-fill), so native Windows/macOS execution remains owed.

- `.github/workflows/ci.yml`: Linux ubuntu-24.04 x LLVM 19.1/17
  required gate (apt.llvm.org, ccache, serial `make test`,
  `make selfhost-check`, driver artifacts + SHA-256 checksums,
  `contents: read`, concurrency cancel, timeouts, pinned actions,
  `fail-fast: false`). Windows windows-2022 x LLVM 19.1/17
  experimental `continue-on-error` native attempt (MSVC env,
  Chocolatey LLVM, MSYS2/MinGW build attempt, `install.ps1` smoke
  only if a driver builds). macOS macos-14 x LLVM 19.1/17
  experimental attempt (Xcode SDK check, Homebrew LLVM, labelled
  build/test/selfhost attempt).
- `.github/workflows/release.yml`: `v*` tags, tag-vs-`nx` VERSION
  check, full serial gate + selfhost, reproducible `release.py`
  zip with checksum verification, draft GitHub release via `gh`.
  GPG signing placeholder activates only with owner-provisioned
  `RELEASE_SIGNING_KEY` / `RELEASE_SIGNING_PASSPHRASE` secrets;
  otherwise the draft is labelled unsigned. No fake signing.
- `.github/dependabot.yml` (weekly github-actions bumps, review
  manually), README `OWNER/REPO` badge placeholders (not a live
  repo), CONTRIBUTING.md exact owner enable steps + known likely
  first-run Windows/macOS failures.
- `tests/ci.py` stdlib-only structural gate wired into
  `make test`. YAML syntax validated locally at tranche time.
- Remainder: owner creates repo + pushes + enables Actions;
  first native Windows/macOS runs and the port fixes they force;
  remove `continue-on-error` per job only after first green;
  signing key provisioning; badge placeholder replacement.
