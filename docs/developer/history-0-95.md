# 0.95 — crypto/tls + ACME (Go parity)

Why: 0.91–0.94 closed net/http, context/concurrency,
database/sql and encoding; the next Go backend pillar is
`crypto/tls` depth — mTLS, SNI multi-cert, cert rotation,
session resumption, cipher/version policy — plus the ACME
client Go services get from autocert. TLS existed since
0.67 as a Python-shaped ssl subset with ALPN added at
0.91; session resumption and cipher configuration were
its labelled remainders.

How: the OpenSSL seam (`std/nx_host/posix_reactor_ssl.inc`)
gains policy setters (max version, cipher list with server
preference, TLS 1.3 ciphersuites, groups), verify-mode and
client-CA-list control, an SNI table whose servername
callback swaps cert/chain/key on the connection (exact +
one-label wildcard, strict mode alerts
unrecognized_name; context policy is inherited because the
context never changes), session tickets/cache controls,
ticket-key rotation, cert/key loading from memory, session
export + wrap-with-session, connection info, X.509
inspection, EC P-256 self-signed generation (including
the RFC 8737 acmeIdentifier extension), CSR generation,
and ES256 account-key/signing helpers. Apple/Windows keep
labelled ENOSYS stubs. `std/nx/ssl.nx` exposes these;
`std/tls.nx` is the Go-shaped layer (TlsConfig validation
+ Go suite-name mapping, TlsCertificate/TlsCertStore with
reload-if-changed by size+mtime, TlsSessionCache,
tls_dial/TlsListener); `std/tls_acme.nx` is the RFC 8555
client (directory, nonce + badNonce retry, JWS ES256,
order, http-01 + tls-alpn-01 present/trigger/poll,
finalize, download) over raw HTTP/HTTPS.

Two details were caught only by testing against real
peers: OpenSSL 3 ticket keys are 80 bytes, not the
48 of older docs (`invalid ticket keys length`), and
Python's `getpeercert()` is empty on unverified contexts,
so SNI/rotation assertions use CA-verified contexts with
hostname checking off where the name is the variable.

Proof: `tests/tls.py` loopback only — Python ssl and Nox
clients/servers cross-check mTLS (good/no/rogue cert,
optional mode), SNI (exact/wildcard/unknown-default/
strict), rotation with an established connection held
open, TLS 1.2/1.3 + cipher/suite/group policy both
directions, session resumption (Nox and Python clients),
tickets-disabled and ticket-key-rotation non-resumption,
expired/wrong-CA rejection, and ACME http-01 (two
domains) + tls-alpn-01 against a labelled local fake ACME
server that verifies JWS + single-use nonces, forces one
badNonce, validates challenges for real, verifies the CSR
and issues from its fake CA; the issued cert is served
and verified. No public CA, no real domains. Handbook
ch31, TLS.md, reference regenerated. The deprecated
`std:py/` alias is extended one release and removed after
0.95. Not stable/1.0.
