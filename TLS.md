# TLS + ACME — Go parity (0.95)

`import "std/tls.nx";` is the Go `crypto/tls` surface and
`import "std/tls_acme.nx";` the ACME client (Go
`autocert` shape). TLS record/crypto is OpenSSL through the
labelled host seam (`std/nx/ssl.nx`); policy, certificate
management and the ACME protocol are pure Nox. Verification
is ON by default everywhere; `insecure_skip_verify` is an
explicit labelled opt-out. Proof is loopback-only:
`tests/tls.py` (policy/mTLS/SNI/rotation matrix plus
fake-ACME issuance) and `tests/item29_tls_acme.py`
(differential against the real OpenSSL `s_server` /
`s_client` tools with locally generated certificates,
plus a scoped fake-ACME http-01 run). No public CA, live
external ACME endpoint, real domain, or production
certificate is claimed; that external evidence remains
owed by the owner (SEMANTICS S6.17).

## Config / policy (`TlsConfig`)

- `min_version`/`max_version` (12/13, max 0 = any),
  validated (`max < min` is err 3601). Minimum floor is
  TLS 1.2, like Go's current default.
- `cipher_suites`: comma-separated Go suite names
  (`TLS_ECDHE_RSA_WITH_AES_128_GCM_SHA256`,
  `TLS_AES_256_GCM_SHA384`, …) split into the TLS ≤1.2
  cipher list (server preference enforced) and TLS 1.3
  ciphersuites. Unknown names are err 3601; unselectable
  OpenSSL lists are rejected at build, never silently
  widened. Already-OpenSSL names pass through.
- `curve_preferences` (colon-separated groups, e.g.
  `X25519:P-256`), `alpn` (comma-separated, server
  preference, no-overlap continues without ALPN),
  `server_name` (SNI + hostname verification),
  `root_ca_file`, `cert_file`/`key_file` (client cert or
  server pair), `handshake_timeout_ms`.
- mTLS: `client_auth` 0 none / 1 request / 2 require
  (Go `ClientAuthType`), `client_ca_file` is both the
  verification roots and the CertificateRequest CA list.
  Require without a CA file is err 3601.
- Sessions: `session_tickets_disabled`,
  `session_cache_timeout_s`, `sni_strict`.
- `build_client_context()` / `build_server_context()`
  return the ssl-layer context; `tls_dial` /
  `tls_dial_session` and `tls_listen` /
  `tls_listen_store` are the Go-shaped helpers
  (err 3603 handshake, errno socket, 3601 config,
  3602 cert).

## Certificates (`TlsCertificate`, `TlsCertStore`)

- `tls_load_key_pair` validates the pair matches and
  inspects it (`TlsCertInfo`: subject/issuer/serial/SANs/
  not-before/not-after epoch/SHA-256 fingerprint/is-CA/
  signature + key algorithm, `valid_at(epoch)`).
  `tls_inspect_cert_file` / `tls_inspect_cert_pem` inspect
  without a key. `tls_selfsigned` makes an EC P-256 pair
  (local/dev). `reload()` re-inspects after rotation;
  failure keeps the old metadata.
- `TlsCertStore`: default pair plus per-hostname SNI pairs
  (exact or one-label wildcard `*.wild.test`), applied to a
  live context by handle. `reload()` re-reads every pair —
  new handshakes get new certs, established connections are
  untouched. `reload_if_changed()` keys on file size+mtime;
  `TlsListener.accept()` polls it before each handshake, so
  rotating files on disk is picked up without a restart.
  Unknown SNI gets the default cert, or aborts with
  `unrecognized_name` when `sni_strict` is set (only when
  SNI certs exist). No SNI gets the default.
- Cert chains load from PEM text (`load_cert_chain_mem`,
  leaf first) for ACME-issued chains; keys from file or
  memory.

## Sessions

- Client: `session_export()` serializes the session (DER);
  `tls_dial_session(..., session)` resumes it and
  `session_reused()` / `info()` report the outcome.
  `TlsSessionCache` is the bounded Go
  `ClientSessionCache` shape (`fetch`/`put`, empty put
  evicts, FIFO bound). For TLS 1.3 read application data
  before exporting so post-handshake tickets are processed.
- Server: tickets on by default (2 TLS 1.3 tickets),
  `session_tickets_disabled` turns issuance off (no TLS 1.3
  resumption), `rotate_ticket_keys()` (listener or context)
  invalidates previously issued tickets. Session-ID cache
  mode/timeout are configurable at the ssl layer.
- `info()` on a connection: version/cipher/ALPN/SNI/
  reused/verify/group/peer subject/issuer/SANs.

## ACME (`AcmeClient`, RFC 8555 subset)

- Directory discovery, `Replay-Nonce` tracking with
  `badNonce` retry (RFC 8555 §6.5), ES256 JWS with an
  EC P-256 account key (load-or-create file, JWK +
  RFC 7638 thumbprint), account creation with contact +
  terms agreement, `newOrder` for multiple DNS identifiers.
- Challenges: **http-01** (key authorization served at
  `/.well-known/acme-challenge/<token>`) and
  **tls-alpn-01** (RFC 8737: self-signed cert with the
  critical `acmeIdentifier` extension
  1.3.6.1.5.5.7.1.31 = SHA-256 of the key authorization,
  ALPN `acme-tls/1`, SAN = domain). Present-then-trigger,
  poll authorization to valid/invalid.
- Finalize with a PKCS#10 CSR (EC key load-or-create, SANs
  for all domains), poll the order, download the PEM chain
  and write it to `cert_out`. Errors 3701 transport,
  3702 directory/account, 3703 challenge, 3704
  order/finalize; `last_error` carries the problem text.
- Transport HTTP or HTTPS (verified against
  `root_ca_file`). Challenge ports default to 80/443 like
  Go autocert and are configurable **for local testing
  only** — a public CA always validates on 80/443.
- Proof: `tests/tls.py` runs a labelled local fake ACME
  server (loopback, `example.test`) that verifies JWS
  signatures and single-use nonces, forces one `badNonce`,
  performs real http-01 fetches and tls-alpn-01 handshakes
  (checking ALPN, SAN and the acmeIdentifier extension),
  verifies the CSR, and issues from its own fake CA. The
  issued cert is then served and verified by Python.

## Labelled limits

- OpenSSL is the TLS engine (not pure Nox); macOS/Windows
  seam returns ENOSYS (no OpenSSL in those link lines),
  native smoke still owed from earlier tranches.
- No OCSP stapling, CRL checking, client-cert selection
  callbacks, TLS 1.3 early data (0-RTT), or
  `GetCertificate`/`GetClientCertificate` callbacks — the
  cert store + strict-SNI policy is the labelled shape.
- ACME: no dns-01, no external account binding, no
  account-key rollover/deactivation, no ARI; one account
  key type (ES256). Renewal scheduling is the caller's
  (inspect `not_after`, re-`obtain`).
- Session cache is in-memory only; exported sessions are
  bearer secrets — store them like keys.

## Pure-Nox X.509 (0.112)

`std/nx/x509.nx` parses and verifies certificates (DER/PEM)
in pure Nox: fields/SAN/extensions, signature verification
(RSA PKCS#1/PSS, ECDSA, Ed25519), chain validation against
trust anchors, expiry/basic-constraints/key-usage checks,
and SAN hostname verification (CRYPTO.md). It is **not**
wired into the TLS handshake path above — the OpenSSL seam
does not expose the peer certificate DER, so handshake
chain verification remains OpenSSL's. Use `x509.nx` for
certificates obtained as files/ACME downloads/pins.
