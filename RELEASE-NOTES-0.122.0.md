> Historical summary. See [snapshot checks](docs/verification/SNAPSHOT.md) for current evidence and missing records.

# Nox 0.122.0 — Release Notes

**Nox 0.122.0 is the first public release of Nox**, the systems language
previously developed and presented under the name **NIX**. The new name is a
branding change only: the `nx` command-line tool, `.nx` source files,
`std:nx` imports, and existing environment-variable names are unchanged, and
existing code needs no changes. See [MIGRATION-NOX.md](MIGRATION-NOX.md).

This is a first public release, **not a Stable / 1.0 release**. Expect
interfaces to keep evolving, and read the limitations below before depending
on Nox in production.

## What Nox is

Nox is a compiled systems language aimed at C-class performance with a
simpler, Python-influenced surface: typed code lowered through LLVM, checked
arithmetic that traps instead of wrapping silently, no null, `Result`/`Option`
instead of exceptions, must-use `Result`, ownership/move discipline in safe
code, `unsafe` as the explicit boundary for raw pointers and extern calls,
structured concurrency with fibers and threads, and a broad standard library
(`std:nx`). Top-level statements run without a `main` function; the function
keyword is `function`.

## Verification status at release

Full detail is indexed in
[docs/verification/README.md](docs/verification/README.md). Headlines:

- Gate: 169 unique suites (170 invocations); single clean gate on both
  LLVMs, serialised on a quiet host, no rerun substitution (30 Dec 2026):
  LLVM 19.1.1 **169/169 suites, 93,907 checks pass / 0 fail / 16 skip**;
  LLVM 17.0.6 **169/169 suites, 93,940 / 0 / 14**. Hello 6,120 B,
  selfhost stage-2/stage-3 byte-identical on both. Detail:
  `evidence/item29-final-gate.md` / docs/verification.
- Campaigns: fuzz **1,000,000 inputs** both frontends, 0 crash/hang;
  differential **100,000 programs** IR-compared, 5,000 x 2 executed,
  0 mismatches; reference model **50,000 evaluated**, 2,500 executed exact.
- Rocq: **983/983 declarations closed**. Traceability over 69 semantic
  clauses: 7 PROVED-SUBSET / 39 PARTIAL / 14 TEST-ONLY / 9 TRUSTED / 0 OPEN.
- Module-private visibility and a checkpoint cleanup contract landed
  with checker gates and Rocq models.
- Release criteria: 40 verified / 26 partial / 2 prior pass / 1 failed /
  2 insufficient (71 items).
- `unsafe` inventory: 1,567 sites, audited as an inventory, not proved.
- Security audit summary: 7 confirmed findings fixed in item 28; the
  4 needs-validation items resolved in item 29 (static symlink escape
  and JWT policy confirmed+fixed, checkpoint runtime-tested, CI
  SHA-pinned). OSV scan: runtime libraries 0 known vulnerabilities
  at queried versions; build-host gcc/python findings are host
  package updates, not shipped code.

Honest labels that travel with these numbers:

- **Not Stable.** 0.122.0 makes no stability commitment.
- **Not a verified compiler.** Proofs cover modelled subsets and selected
  translation-validation paths; the frontend outside proved fragments, the
  LLVM backend, and the C seed/runtime boundary remain trusted.
- **N60 (security reporting channel) is the one failed criterion**, pending
  enablement of GitHub private vulnerability reporting on the public
  repository. Until that is enabled and announced, there is no established
  private reporting channel; do not file sensitive reports as public issues.

## Downloads, signing, and checksums

- Release artifacts are **unsigned**. There is no code-signing certificate or
  package signature for 0.122.0, on any platform.
- Each artifact ships with a **SHA-256 sidecar** checksum file. Verify the
  checksum of every download against its sidecar before use, and obtain both
  from the same official release location. A matching SHA-256 shows the file
  you downloaded is the file that was published; because artifacts are
  unsigned, it does not by itself prove who published it.

## Platform status

- **Linux** is the primary, fully gated platform for this release.
- **Windows**: a cross-built compiler is provided, but building programs
  requires a user-supplied **`libLLVM.dll`** matching the toolchain, and
  **native Windows build/run smoke testing is still owed** — Windows support
  in 0.122.0 is not yet verified on a real Windows machine end to end. Some
  subsystems (for example TLS, SQLite, async paths) may report not-implemented
  on Windows in this release.
- **macOS**: Mach-O binaries (x86_64 and arm64) are produced **unsigned and
  unexecuted** — they have not been run on a real Mac, and signing/notarization
  is not in place. Treat macOS artifacts as experimental until native smoke
  testing is done and announced.

## Compatibility

- No source, CLI, file-extension, import-path, or environment-variable changes
  are required by the NIX → Nox rename. `nx`, `.nx`, and `std:nx` stay as they
  are; there is no `nox` CLI, no `.nox` extension, and no `NOX_*` environment
  namespace in this release. Details in [MIGRATION-NOX.md](MIGRATION-NOX.md).
- Because 0.122.0 is not Stable, language and library compatibility between
  0.x releases is best-effort, not guaranteed.

## Support

Support is owner-only and best-effort, for the current minor release line
only. Security reporting is pending GitHub private vulnerability reporting
enablement (criterion N60, above); that channel will be announced once
enabled and confirmed.
