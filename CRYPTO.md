# Cryptography — pure-Nox depth (0.112)

`std/nx/` gains a public-key cryptography stack written in
pure Nox: no externs in the new modules, and a program that
imports only them links neither the host seam object nor
libcrypto (checked with `ldd` in `tests/crypto_depth.py`).
This is the contract and the honest limit list. **Not
externally audited. No FIPS claim.** Treat it as
production-shaped but unaudited cryptography: the algorithms
and encodings are standard and cross-checked against
OpenSSL, the implementation has had no independent review.

## Modules

| Module | Contents |
|---|---|
| `bignum.nx` | 26-bit-limb bignums, Knuth D division, extended-Euclid inverse, Montgomery multiplication (fixed limb count, mask-selected conditional subtraction), fixed-length modpow |
| `crypto_hash.nx` | SHA-256/384/512, legacy SHA-1 (verify-only), HMAC, hex. Separate from `hashlib.nx` so crypto programs do not transitively link the host seam |
| `crypto_rng.nx` | OS CSPRNG bytes from `/dev/urandom` via the `read_file` builtin (POSIX; err 5 elsewhere, never a weak fallback) |
| `ct.nx` | Constant-time compare/select/zeroize helpers |
| `der.nx` | Strict ASN.1 DER encode/decode (definite minimal lengths, no multi-byte tags), PEM |
| `rsa.nx` | RSA keygen (Miller-Rabin, e=65537, 1024–4096 bits), PKCS#1 v1.5 sign/verify, RSA-PSS, RSA-OAEP, CRT + blinding, SPKI/PKCS#1/PKCS#8 |
| `ecdsa.nx` | ECDSA P-256/P-384, RFC 6979 deterministic nonces, DER/raw signatures, SPKI/PKCS#8/SEC1 |
| `x25519.nx` | RFC 7748 ladder, all-zero shared-secret rejection, SPKI/PKCS#8 |
| `ed25519.nx` | RFC 8032 sign/verify, small-order rejection, SPKI/PKCS#8 |
| `x509.nx` | Certificate parse (fields/SAN/extensions), signature verify (RSA PKCS#1/PSS, ECDSA, Ed25519), chain validation vs trust anchors, hostname verification |
| `x509_issue.nx` | Local-CA certificate issuance (RSA/ECDSA/Ed25519 issuers) |
| `aes.nx` / `chacha.nx` | Existing AES/ChaCha20-Poly1305; 0.112 removes their transitive host-seam import and makes the AES S-box computed (below) |

## Per-operation provenance

Everything above is pure Nox **except**:

- **Entropy**: key generation, PSS salt, OAEP seed and RSA
  blinding draw from `/dev/urandom` (the OS CSPRNG) through
  `crypto_rng.nx`. Deterministic `*_with_random` /
  `*_with_seed` variants exist for test vectors; a seed is
  the whole entropy of anything derived from it.
- **TLS handshake/record crypto** in `std/tls.nx` remains
  OpenSSL through the labelled host seam, including its
  certificate verification. `x509.nx` verifies certificates
  obtained as DER/PEM (files, ACME downloads, pinning) in
  pure Nox; it is not yet wired into the TLS handshake path
  (the seam does not expose the peer certificate DER), so a
  TLS connection's chain is still verified by OpenSSL.
- `ssl.nx` certificate inspection/self-signed/CSR helpers
  remain OpenSSL-seam operations, labelled there.

## Algorithms and parameters

- RSA: 1024–4096-bit keygen (2048+ recommended; operations
  accept ≥1024-bit keys), e=65537 generated, odd e≥3 parsed.
  PSS uses MGF1 with the message hash, salt = hash length by
  default. OAEP uses MGF1 with the message hash. PKCS#1 v1.5
  encryption is deliberately not offered. SHA-1 signatures
  verify only, never produced.
- ECDSA: P-256 (SHA-256) and P-384 (SHA-384) defaults; other
  SHA-2 hashes accepted. No low-s normalization (RFC 6979
  vectors match byte-for-byte); verification accepts both.
- X25519: contributory-behaviour check — all-zero output is
  err 2, never returned as a secret.
- Ed25519: cofactorless verification, S < L enforced,
  small-order public keys and R rejected.
- X.509: SAN dNSName (one-label wildcard) and IP hostname
  matching, no CN fallback; basic constraints, path length,
  key usage, expiry checked; unknown critical extensions
  rejected (including name constraints, which are not
  modelled). No CRL/OCSP revocation, name-constraint or
  policy processing. CRL-distribution/policy/AIA extensions
  are recognised but not enforced.

## Side-channel scope

Source-level measures: fixed-length scalar multiplication
(double-and-add-always with mask selection), Montgomery
arithmetic at fixed limb counts with mask-selected
conditional subtraction, square-and-multiply-always modpow
(fixed-length variant for private exponents), RSA blinding
and CRT, constant-time tag/signature comparison, OAEP
decode with accumulated validity and a single error code,
computed AES S-box (GF(2^8) addition-chain inverse, no
secret-indexed tables) with mask-based GF multiplication
and GHASH, and `wipe()`/`ct_zeroize` for key material.

Not promised: machine-level constant time. LLVM may
transform mask arithmetic, caches/speculation/power are out
of scope, operand lengths (key size, message length) are
not hidden, and bignum division/Euclid (used in key
generation and import, not in per-message private
operations) is variable-time. Zeroization is best-effort:
copies the caller made are the caller's responsibility.

## Verification

`tests/crypto_depth.py`: RFC 6979/7748/8032 and FIPS 197 /
NIST GCM known-answer vectors, bignum cross-checks against
Python bigint, Wycheproof-style negatives (small-order
points, non-canonical S, zero/out-of-range ECDSA r/s,
tampered PSS/OAEP, wrong label, expired/untrusted/
tampered chains, hostname mismatch), and live OpenSSL CLI
cross-checks in both directions (RSA PKCS#1/PSS/OAEP,
ECDSA P-256/P-384, Ed25519, X25519, and an OpenSSL-issued
CA chain verified in pure Nox) when `openssl` is present.
