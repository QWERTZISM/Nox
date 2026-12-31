# Security policy — Nox

## Reporting a vulnerability

Report vulnerabilities privately through **GitHub private
vulnerability reporting** on the Nox repository
(github.com/QWERTZISM/Nox: Security tab → Report a vulnerability).
Do not open a public issue for an unfixed vulnerability. Private
reporting must be enabled in the repository settings at creation;
until that toggle is confirmed on, criterion N60 is labelled
pending enablement. Status: 0.122.0 is the first public release,
not Stable, explicitly unsigned with SHA-256 sidecars — verify the
sidecar, and do not trust any copy claiming to be signed.

Please include: compiler version (`nxc-self --version`, which names
the LLVM backend), target, a minimal `.nx` reproducer, and whether
the issue is a miscompilation (accepted program with wrong or unsafe
behaviour), a checker bypass (ownership/exposure rule not enforced),
or a compiler crash/hang on trusted input.

## Supported versions

Only the current 0.x minor release is supported. The upgrade window
is 0.48+ (COMPATIBILITY.md); older snapshots receive no fixes.

## Security model and honest boundaries

- **Trusted input.** The compiler is built and adversarially tested
  (0.49: ownership model checking, malformed-source fuzzing with no
  crash/hang, structured boundary cases) to fail with located
  diagnostics rather than crash, but it is not hardened as a
  sandbox for hostile source. Guard budgets bound resource use;
  they are not a security boundary.
- **Safe subset.** Checked arithmetic/bounds/casts, ownership and
  exposure checking, and deterministic cleanup are enforced in safe
  code. `unsafe` blocks, `extern` calls, raw pointers, MMIO and the
  trusted-length primitives (`text_byte`/`text_part`/`text_join`,
  reserved names) are explicit boundaries: misuse there — including
  over-stating a trusted length, which can read adjacent memory —
  is a contract violation, not a compiler bug.
- **Panics.** A panic prints reason/location/backtrace to
  stderr and exits 101 with no unwinding or cleanup
  (SEMANTICS S0). Allocation failure panics definedly
  (fault-injection tested, 0.53); a panic during allocation runs no
  destructors, so no leak report follows it.
- **Network surface and package trust boundaries.** The
  compiler driver (`nxc-self`) and the LSP server contain no
  network code; the LSP speaks stdio to its parent process
  only. The `nx` launcher's package commands are the only
  network-shaped surface, and only when explicitly invoked
  with `--registry URL`, `--proxy URL`/`NXPROXY`, or
  `registry-serve`/`proxy-serve` (PACKAGES.md). There is no
  public registry or proxy (no hosted domain yet);
  the shipped server is a local/loopback proof. Trust model:
  registry/proxy content is untrusted until verified —
  installs verify the signed envelope and lockfile pins
  before vendoring, publisher keys are trust-on-first-use
  (compare the fingerprint out of band), and a substituted
  registry cannot change a locked install. Tokens come from
  the environment or a token file, never argv. The offline
  routes (`nx install --locked --offline`, `--mirror DIR`)
  use only the local cache/mirror and perform no network
  access; path/vendored dependencies build fully offline.
  Do not send registry tokens over an untrusted network:
  the local server has no TLS termination (use a proxy).
- **Supply chain.** Release archives are deterministic
  (`release.py`: sorted entries, fixed timestamps, per-file SHA-256
  manifest, `.sha256` sidecar). Verify the sidecar before building.

## Cryptography (0.112)

The `std/nx/` public-key stack (RSA/ECDSA/X25519/Ed25519/
X.509, CRYPTO.md) is pure Nox and **not externally
audited**; no FIPS claim is made. Entropy comes from the
OS CSPRNG (`/dev/urandom`); deterministic seed APIs are
test-vector tools, not key generation. Side-channel
measures are source-level (fixed-length scalar
multiplication, Montgomery arithmetic, mask selection,
computed AES S-box, constant-time compares, best-effort
zeroization) — not a machine-level constant-time guarantee.
TLS handshake/record crypto remains OpenSSL via the
labelled host seam; pure-Nox X.509 verification covers
certificates obtained as DER/PEM. Report vulnerabilities
through GitHub private vulnerability reporting (above).
