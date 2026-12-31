# 0.112 — Cryptography depth

Pure-Nox public-key stack in std/nx/: bignum (26-bit limbs,
Knuth D, Montgomery), crypto_hash, crypto_rng (/dev/urandom),
ct, der (strict), rsa (keygen/PKCS1/PSS/OAEP/CRT+blinding),
ecdsa P-256/P-384 (RFC 6979), x25519, ed25519, x509 +
x509_issue. AES S-box computed per byte, GHASH mask-based;
aes/chacha dropped transitive host-seam import. KATs +
negatives + OpenSSL cross-checks in tests/crypto_depth.py.
Not externally audited, no FIPS claim; TLS handshake remains
OpenSSL seam (CRYPTO.md). Gates 12,526 PASS, 5 skipped (LLVM 19.1.1),
0 warnings; selfhost byte-identical; parity vs 0.111
78 examples, 55 IR-identical modulo version, 23 same-error, 0 diffs; upgrade+recovery from 0.111 verified (see
release report).
