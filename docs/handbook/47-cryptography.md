# Cryptography: RSA, ECDSA, X25519, Ed25519, X.509 in pure Nox

## The problem

Before 0.112 the standard library had symmetric crypto
(AES, ChaCha20-Poly1305, Fernet) but no public-key depth:
no RSA, no ECDSA, no X25519, no Ed25519 in the library,
and certificate handling only through the OpenSSL host
seam. Anything needing signatures, key agreement or
certificate verification outside a TLS handshake had to
leave Nox.

## Why this feature exists

0.112 adds the stack as pure Nox in `std/nx/` — no
externs, and a program importing only the new modules
links neither the host seam nor libcrypto (the test suite
checks this with `ldd`). Entropy is the one external
input: `/dev/urandom`, the OS CSPRNG, read through the
language's `read_file` builtin.

## How it was built

- `bignum.nx`: 26-bit limbs, chosen so a product plus
  carry fits signed 64-bit checked arithmetic. Knuth
  Algorithm D division, extended-Euclid inverse, and
  Montgomery multiplication at a fixed limb count with
  mask-selected conditional subtraction.
- `rsa.nx`: key generation by trial division +
  Miller-Rabin, CRT private operations with blinding,
  PKCS#1 v1.5 / PSS / OAEP with strict decoding.
- `ecdsa.nx`: Jacobian coordinates, fixed-length
  double-and-add-always scalar multiplication, RFC 6979
  deterministic nonces.
- `x25519.nx` / `ed25519.nx`: fixed-iteration ladders,
  all-zero and small-order rejection.
- `der.nx` + `x509.nx` + `x509_issue.nx`: strict DER,
  certificate parsing, signature and chain verification,
  hostname matching, local-CA issuance.
- `aes.nx`: the S-box is computed per byte in GF(2^8)
  instead of table lookup, and GHASH is mask-based.

Each layer was verified against Python bigint / hashlib
simulations before the Nox code was written, then against
published vectors (RFC 6979/7748/8032, FIPS 197) and the
OpenSSL CLI in both directions.

## The honest limits

Not externally audited, no FIPS claim. Side-channel
measures are source-level, not a machine-level
constant-time guarantee. TLS handshake crypto remains
the labelled OpenSSL seam; pure-Nox X.509 verification
covers certificates obtained as DER/PEM. CRYPTO.md is
the full contract.

## What breaks without it

Before 0.112, signing a token, agreeing a key or checking
a certificate outside TLS meant shelling out to OpenSSL or
not doing it at all. The symmetric-only library also had
a table-driven AES S-box, whose cache behaviour leaks key
material to a co-located attacker.

## Exercise

Generate an Ed25519 key with `ed25519_generate`, sign a
message, and verify it with the public key from
`ed25519_spki_der` after parsing it back. Then flip one
byte of the signature and watch verification return
`false`, not an error.

## Common mistake

Using a deterministic `*_with_seed` / `*_with_random`
variant for real keys. Those exist for test vectors; a
seed is the whole entropy of anything derived from it.
Use the plain `*_generate` functions, which draw from
the OS CSPRNG.
