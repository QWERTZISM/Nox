# Publish checklist — Nox 0.122.0 (first public release)

Status: prepared locally, **not yet pushed**. Proposed repository:
**github.com/QWERTZISM/Nox, public**, tag `v0.122.0`. Publish only
after the owner confirms the exact repository and visibility.

- [x] Name: **Nox** (renamed from development name NIX; `nx` CLI,
  `.nx` files, `std/nx/` unchanged — MIGRATION-NOX.md).
- [x] Version `0.122.0`, not Stable / not 1.0, explicitly unsigned
  with SHA-256 sidecars.
- [x] Support: owner-only, best-effort, current minor only.
- [ ] Security channel: GitHub private vulnerability reporting
  (SECURITY.md). **Enable it in repository settings at creation**;
  criterion N60 is pending that toggle.
- [ ] Review and restore the six records named in release.py REPORTS.
  Check the packaged manifest for missing reports.
- [ ] Verify the private form as a non-maintainer. Replace the pending
  notice in SECURITY.md with a standalone line reading
  `Private reporting verified: QWERTZISM/Nox` and update PROVENANCE.json.
  Public packaging also checks the live setting using authenticated gh.
- [ ] Supply the test run URL and commit via --gates. For development
  only, use python3 release.py --snapshot.
- [ ] Owner confirms repository `QWERTZISM/Nox` + public.
- [ ] Create repo, push, enable private vulnerability reporting,
  enable GitHub Actions, create release `v0.122.0` with assets:
  source zip, Linux tarball, website zip, Windows kit,
  SHA256SUMS, release notes (RELEASE-NOTES-0.122.0.md).
- [ ] After first CI run: add real badges only then.
- External verification after release (not claimed): native
  Windows smoke with libLLVM.dll, native macOS smoke, independent
  consumers.
