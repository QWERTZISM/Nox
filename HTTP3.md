# HTTP/3 / QUIC assessment (0.91) — not claimed

**Status: HTTP/3 and QUIC are not implemented and not
claimed.** Nothing in this tree speaks QUIC or HTTP/3, no
Alt-Svc h3 advertisement is emitted, and no test exercises
them. This document is the assessment the 0.91 net/http
depth tranche asked for: what it would take, what it would
cost, and the recommended order if the owner queues it.

## What Go has

Go's standard library does not ship HTTP/3 either:
`net/http` covers HTTP/1.1 and HTTP/2 (h2 over TLS ALPN,
h2c in `golang.org/x/net/http2/h2c`). HTTP/3 in the Go
ecosystem is `quic-go` + `quic-go/http3`, a large external
dependency implementing QUIC (RFC 9000/9001/9002), QPACK
(RFC 9204) and HTTP/3 (RFC 9114). So for Go `net/http`
parity — the stated target of `std/web` — HTTP/3 is
explicitly out of the standard-library surface, and 0.91
matches the stdlib surface without it.

## What an implementation would require

1. **UDP transport seam.** The socket seam has UDP
   sendto/recvfrom; a QUIC endpoint additionally needs
   batched datagram I/O, ECN, GSO/GRO for performance, and
   path-MTU probing. The reactor is TCP/epoll-shaped; UDP
   readiness fits epoll, but per-datagram allocation in the
   current seam would dominate.
2. **TLS 1.3 handshake integration.** QUIC carries its own
   TLS 1.3 handshake with the QUIC transport parameters in
   an extension and keys exported per encryption level.
   OpenSSL exposes this only through its QUIC API
   (`SSL_set_quic_method` in 3.0-era, the newer
   `SSL_new_listener`/`SSL_accept_connection` QUIC stack in
   3.2+); the build VM's OpenSSL is 3.0.13, which has the
   callback API but no built-in QUIC. That means either
   implementing the QUIC packet protection / frame layer in
   Nox over OpenSSL crypto callbacks (the quic-go shape,
   with TLS in the seam), or vendoring a QUIC library
   (ngtcp2 + nghttp3), which contradicts the pure-Nox
   protocol rule the rest of `std/web` follows and adds two
   C dependencies to every backend binary.
3. **QUIC itself.** Packet parsing/protection (header
   protection, AEAD, key update), streams with flow
   control, ACK/loss recovery (RFC 9002 congestion control),
   connection migration, Retry/Version Negotiation,
   0-RTT with replay caveats. This is the largest single
   protocol in the web stack — comparable to the whole
   existing HTTP/2 + HPACK implementation several times
   over, with timing-sensitive retransmission logic the
   synchronous handler model does not currently have.
4. **QPACK + HTTP/3 mapping.** QPACK is HPACK-like but with
   encoder/decoder streams and blocking semantics; the
   HTTP/3 frame layer then maps onto the same WebApp
   dispatch used for h2/HTTP/1.1 in `std:web/http_depth`,
   which is the one part that is already shaped correctly
   (`ctx.protocol` would become `"h3"`).

## Cost / benefit

Benefit today: browser-facing latency under loss and
connection migration. The current users of `std/web` are
JSON APIs and WebSocket services on Linux (see WEB.md),
where h2-over-TLS plus HTTP/1.1 fallback covers Go stdlib
parity. Cost: a multi-tranche protocol with a new UDP
reactor path, TLS-1.3-only handshake plumbing through a
3.0-era OpenSSL callback API, and interop testing against
quic-go/curl-h3 (the VM curl has no HTTP/3 support, so
even the test peer would need building first).

## Recommendation

Do not queue HTTP/3 before: (a) TLS termination inside the
epoll reactor (concurrent TLS without a proxy), (b) the
remaining data-client live proofs, and (c) an owner
decision on vendoring ngtcp2/nghttp3 versus a pure-Nox
QUIC. If queued, sequence it as: UDP reactor seam →
TLS 1.3 QUIC handshake callbacks → QUIC packet/stream/
recovery core with quic-go interop → QPACK/HTTP/3 mapping
onto WebApp dispatch → Alt-Svc advertisement. Until then:
**HTTP/3/QUIC not claimed.**
