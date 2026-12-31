# 0.91 — net/http depth

Go `net/http` parity depth for `std/web`. Not stable/1.0.

## How it works

- ALPN in the OpenSSL seam: `nx2_ssl_ctx_set_alpn` parses a
  comma-separated preference list into RFC 7301 wire form;
  clients offer it, servers select with a callback in
  server-preference order, no overlap continues without
  ALPN (HTTP/1.1 fallback). `nx2_ssl_alpn` reports the
  negotiated protocol. Windows/macOS stubs return ENOSYS
  like the rest of the ssl group.
- `H2Connection` gained an optional TLS transport
  (`attach_tls`); frame code is unchanged, `send_raw`/`fill`
  branch on it. `std/web/http_depth.nx` builds
  `HttpsServer<T>` (one `WebApp` dispatched for h2 and
  HTTP/1.1, `ctx.protocol` distinguishes) and
  `https_connect`/`h2_connect_tls` clients on top. The TLS
  accept loop is synchronous — reactor TLS termination is
  the labelled remainder, not a silent gap.
- Timeouts are per-connection phases in the reactor
  (idle/headers/body) with monotonic deadlines set at first
  byte; reap answers 408 for header/read expiry, closes
  pending writes past the write deadline, and silently
  closes idle expiry. Shutdown is a drain state in the
  serve loop; the supervisor signals all workers before
  waiting.
- Middleware is recursion (`dispatch_chain`) because
  `WebContext` is move-only: before hooks in order, after
  hooks unwind in reverse, short-circuit falls out of the
  recursion shape.
- pprof: seam functions read `/proc/self` (threads, RSS,
  fds), `mallinfo2`, `getrusage`, and the async task table
  (fiber dump); CPU profile is SIGPROF/ITIMER_PROF with a
  fixed PC histogram, symbolised by `dladdr` at dump time.
  `_GNU_SOURCE` is now defined for Linux in the seam
  (dladdr/REG_RIP).

## Evidence and limits

`tests/http_depth.py` (53 checks): middleware order and
short-circuit, pprof index/goroutine/heap/cmdline/profile,
header/read/idle/write timeouts, drain + shutdown deadline
+ supervised shutdown, TLS ALPN h2/http1/no-ALPN via curl,
Python ssl and the Nox client, wrong-CA rejection, exact
connection accounting, heap audit clean. Full serial gates
10,305 PASS / 3 skipped, LLVM 19.1.1; parity vs 0.90 on 55 examples 0 IR
diffs; selfhost byte-identical; upgrade+recovery from 0.90
verified. Limits: synchronous TLS loop, WebSocket/SSE over
TLS 501, HTTP/3/QUIC assessed in HTTP3.md not claimed,
`std:py/` alias extended one release (removed after 0.91).
