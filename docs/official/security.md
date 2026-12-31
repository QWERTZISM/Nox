# Security (0.122.0)

## Reporting a vulnerability

Report privately through **GitHub private vulnerability
reporting** on github.com/QWERTZISM/Nox (Security tab). Do not
open a public issue for a vulnerability. Enablement of private
reporting on the public repository is pending confirmation at
first publish (criterion N60, labelled pending until enabled).
The root policy is [SECURITY.md](../../SECURITY.md); this page
mirrors it.

Please include: compiler version (`./nxc-self --version`, which
names the LLVM backend), target, a minimal `.nx` reproducer,
and whether the issue is a miscompilation (accepted program
with wrong or unsafe behaviour), a checker bypass (ownership/
exposure rule not enforced), or a compiler crash/hang on
trusted input.

## Supported versions

Only the current 0.x minor release is supported, best effort.
The upgrade window is 0.48+; older snapshots receive no fixes.
There is no Stable support commitment yet, and the support
owner, window, advisory process, and end-of-support dates are
github.com/QWERTZISM/Nox. See [SUPPORT.md](../../SUPPORT.md).

## Security model and honest boundaries

- **Trusted input.** The compiler is adversarially tested to
  fail with located diagnostics rather than crash, but it is
  not hardened as a sandbox for hostile source. Guard budgets
  bound resource use; they are not a security boundary.
- **Safe subset.** Checked arithmetic/bounds/casts, ownership
  and exposure checking, must-use `Result`, Send/Sync boundary
  checks, and deterministic cleanup are enforced in safe code.
  Safety is not Rust-class overall: a panic is process death
  (exit 101, no unwinding), there are no lifetime-parameterized
  borrows crossing threads or guard types, and raw statics and
  integer addresses remain the programmer's responsibility
  (`--strict-threads` covers statics).
- **Unsafe boundary.** `unsafe` blocks, `extern` calls, raw
  pointers, MMIO, inline assembly, `unsafe impl Send/Sync`,
  and the trusted-length primitives (`text_byte`/`text_part`/
  `text_join`, reserved names) are explicit boundaries; misuse
  there — including over-stating a trusted length, which can
  read adjacent memory — is a contract violation, not a
  compiler bug. The boundary is audited and enumerated, not
  assumed: 1,567 sites recounted at item 28-G (900 blocks /
  42 impls / 625 externs); channel type confusion ×6 fixed by
  payload type tags, checkpoint longjmp ×2 contained/labelled
  (not class-c = 0), stated openly. See
  [formal verification](formal-verification.md).
- **Panics.** A panic prints reason/location/backtrace to
  stderr and exits 101 with no unwinding or cleanup;
  allocation failure panics definedly. Server isolation is by
  supervisor worker restart, not unwinding.
- **Network and package trust.** The compiler driver and the
  LSP server contain no network code; the LSP speaks stdio to
  its parent only, and its rename is scope-blind, so review
  rename edits. The `nx` launcher's package commands are the
  only network-shaped surface, and only when explicitly invoked
  with a registry/proxy option or `registry-serve`/
  `proxy-serve`. There is no public registry or proxy (domain/
  hosting github.com/QWERTZISM/Nox); the shipped server is a local/
  loopback proof with no TLS termination. Registry/proxy
  content is untrusted until verified: installs verify the
  signed envelope and lockfile pins before vendoring, publisher
  keys are trust-on-first-use (compare fingerprints out of
  band), and a substituted registry cannot change a locked
  install. Tokens come from the environment or a token file,
  never argv. Offline routes use only the local cache/mirror.
- **Supply chain.** Release archives are deterministic (sorted
  entries, fixed timestamps, per-file SHA-256 manifest,
  `.sha256` sidecar); verify the sidecar before building.
  Releases are currently unsigned; the signing identity is
  github.com/QWERTZISM/Nox.
- **Platforms.** Native Windows and macOS execution are owed;
  Windows evidence is Wine and macOS evidence is cross-built
  Mach-O, unexecuted. Do not deploy on either platform on the
  strength of this documentation. See [targets](targets.md).

## Cryptography

The pure-Nox public-key stack in `std/nx/` (RSA/ECDSA/X25519/
Ed25519/X.509) is **not externally audited** and no FIPS claim
is made. Entropy comes from the OS CSPRNG; deterministic seed
APIs are test-vector tools, not key generation. Side-channel
measures are source-level (fixed-length scalar multiplication,
constant-time compares, best-effort zeroization), not a
machine-level constant-time guarantee. TLS handshake/record
crypto remains OpenSSL via the labelled host seam where
available, and returns ENOSYS on Windows/macOS rather than
faking it. See [CRYPTO.md](../../CRYPTO.md) and
[TLS.md](../../TLS.md).
