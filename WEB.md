# Nox Web — backend framework (0.122.0)

Pure-Nox web framework and data clients in `std/web/`, built on
the tier-2 socket/SSL/threading seam. Goal: replace Go
`net/http` services. Frontend-only (seed rejects `std/web`
imports like other frontend libraries); build with
`--strict-threads`.

## Concurrency model (spike verdict)

Killable spike, C prototypes, loopback, shared 1.5-CPU box
(thresholds preset: kill at 10k idle RSS >150 MiB or req/s
<50% of best):

| model | 1k idle RSS | 3k idle RSS | 64-conn req/s | p50 |
|---|---|---|---|---|
| thread-pool (64) | 2.53 MiB | 2.54 MiB | 89–92k | 464–499 µs |
| fibers (ucontext) | 10.42 MiB | 27.97 MiB | 80–84k | 566–579 µs |
| epoll reactor | 5.61 MiB | 13.48 MiB | 92–98k | 460–468 µs |

Fiber switch 750 ns vs thread handoff 6.1 µs. 10k idle was
fd-capped at 4096 in the spike harness for all three.
**Winner: epoll reactor** — best req/s and p50, idle memory
~4 KB/connection, no per-connection stack, synchronous handler
code (no closures/async needed). Fibers not chosen for 0.68: 2× idle memory
of epoll, slowest req/s, stackful runtime complexity.
Spike child recommended fiber-per-connection long-term;
recorded as remainder. Nobody crossed preset kill
thresholds; pool killed structurally (192/256 starved). Thread
pool killed as server core: idle connections queue behind 64
workers (head-of-line), 515 MiB virtual stacks; kept as the
task/channel API for CPU work.

Server = epoll reactor workers (`SO_REUSEPORT`) under a
supervisor process (nginx model). A panic in a handler kills
only its worker (exit 101, panic reason/location/backtrace on
the inherited worker stderr); the supervisor logs the panic
and restarts it (fault-isolation test in `tests/web.py`). Workers recycle after
`max_requests_per_worker` requests (default 20,000) to bound
legacy-string arena growth (~1.4 KB/request measured).

## API sketch

```Nox
import "std:web/web";
class Api extends WebApp {
    public constructor() {super();}
    public override function handle_route(ctx:WebContext):WebContext {
        if ctx.route_id==0 {ctx.text(200,"ok");}
        else {ctx.json_error(404,"not found");}
        return move ctx;
    }
}
let app=Api();
app.get("/health",0);
let config=WebServerConfig();
config.port=8080;
config.workers=4;
config.reuseport=true;
let code=web_serve_supervised<Api>(move app,move config);
set_exit_code((int)code);
```

Routes: `:param`, `*wildcard`, method `*`; 404/405 split.
Middleware built in: CORS + preflight, per-IP rate limit,
bearer auth hook (`/health` open), request logging, static
files (ETag/304, traversal rejected), gzip. Context helpers:
JSON body/response, validation, cookies, HMAC-signed sessions,
multipart upload parsing, SSE, WebSocket upgrade + echo
handler override.

Safety floor: header/body/URI/header-count caps, max
connections with 503 backpressure, keep-alive cap, chunked
decoding, worker recycling.

## net/http depth (0.91)

Timeouts on `WebServerConfig`, Go `http.Server` shape (0
disables each; defaults in parentheses):
`read_header_timeout_ms` (10,000) bounds first byte to
complete headers, `read_timeout_ms` (10,000) the whole
request read from first byte — deadlines never slide on
partial data, so slowloris is bounded — both answer 408 and
close; `write_timeout_ms` (30,000) bounds dispatch start to
response fully written, pending writes past the deadline
are closed; `idle_timeout_ms` (60,000) bounds keep-alive
idle between requests (silent close). A first request that
never starts is bounded by the header timeout from accept.

Graceful shutdown: SIGINT/SIGTERM stops accepting, closes
idle and WebSocket (hijacked, as in Go) connections, and
drains in-flight requests and pending writes until
`shutdown_timeout_ms` (5,000; 0 = no deadline); responses
during drain carry `Connection: close`, a second signal
forces exit, and the supervisor forwards SIGTERM to all
workers first, waits the drain budget plus slack, then
kills stragglers.

Middleware: `app.use(id)` registers id-based middleware
(handlers are not func values here, same shape as routes);
override `handle_middleware_before/after(ctx,id)`. Before
hooks run in registration order, after hooks in reverse
(onion); a before hook that responds short-circuits the
handler and later before hooks, entered after hooks still
run. User middleware is outermost, then CORS/rate-limit/
auth/pprof/static/routes. `ctx.set_item/get_item` passes
per-request values along the chain; `ctx.protocol` is
`"HTTP/1.1"` or `"h2"`, `ctx.started_ms` the dispatch start.

pprof endpoints, opt-in `app.pprof_enabled=true` (default
off; auth and rate limit still apply, middleware wraps
them), full profiler since 0.110 (PROFILE.md is the
contract): `/debug/pprof/` index, `goroutine` (Nox fiber
dump with park waits + OS thread dump; `?format=folded`
adds folded fiber/thread lines; there are no goroutines),
`heap`/`allocs` (allocation-site profile with in-use
tracking + process stats + web counters;
`?format=proto|folded`, `heap/start?rate=N`, `heap/stop`),
`block`/`mutex` (contention by waiting stack;
`block/start?min_ns=N`, `block/stop`), `cmdline`,
`symbol?pc=`, `flamegraph` (SVG of the accumulated CPU
profile), and `profile?seconds=N` / `profile/start` +
`profile/stop` (SIGPROF CPU sampling at 100 Hz with
symbolised stacks; `?format=proto|folded|text`, default
text for 0.91 compatibility — Go clients pass
format=proto; the seconds form blocks the serving worker).
Heap/block tracking must be started before the work to be
measured. Linux executed; other POSIX labelled partial,
Windows ENOSYS. CPU profiling refuses to start if another
handler owns SIGPROF.

Tasks: `web_spawn`, `WebChannel<T>` (send/recv/timeouts/close),
`web_select2` (two long long channels; subset, not Go select),
`WebContextToken` cancellation/deadlines.

## Request context (0.92)

Every dispatch creates a request `Context` (Go
`r.Context()`): deadline from `app.request_timeout_ms`
(0 = none), ambient via `context_current()` in middleware
and handlers, cancelled when dispatch returns.
`ctx.ctx()` clones it for errgroups/clients;
`ctx.set_ctx_value(name,value)` enriches it in middleware.
Client disconnect during a synchronous handler is observed
only at the next read (labelled; the deadline and explicit
cancel still apply). DB/HTTP client ctx forms
(`request_ctx`, Redis `command_ctx`, PG `query_ctx`/
`execute_ctx`/`checkout_ctx`) fail fast when cancelled
(err 1004, deadline 1005) and bound socket timeouts by the
remaining time; discard the client after a ctx error.

## Data clients (pure-Nox wire protocol)

- PostgreSQL: startup, trust/cleartext/MD5/SCRAM-SHA-256
  (server signature verified), simple + extended parameterized
  queries (`$1..$n`, NULLs), text-format rows, transactions,
  TLS via SSLRequest, pool (checkout/checkin, no blocking
  wait), migrations (`_nix_migrations`).
- Redis RESP2: generic command + pipeline, typed helpers
  (ping/auth/select/set/get/del/incr/expire/hset/hget), TLS.
  Values are legacy strings: binary/NUL payloads are a
  documented limitation. Live-server proof pending (no
  redis-server in the build VM; fake-server protocol tests).
- MySQL (0.81, `std:web/mysql`): HandshakeV10, native +
  caching_sha2 fast auth, text + prepared parameterized queries,
  binary rows, pool. Fake-server proof (no live mysqld in VM);
  non-TLS RSA full auth unimplemented (err 1007).

## HTTP/2, protobuf, gRPC (0.81, TLS ALPN 0.91)

`std:web/http2` client+server (HPACK/Huffman, multiplexing, flow
control) over h2c; curl/nghttp2 interop executed.
`std:web/protobuf` wire format + `tools/proto_codegen.py`
.proto subset; `std:web/grpc` unary/streaming over HTTP/2 loopback
(real-gRPC interop not run; identity compression only).

TLS ALPN (0.91): the ssl seam negotiates ALPN
(`PySslContext.set_alpn_protocols("h2,http/1.1")`, server
preference order, no overlap continues without ALPN;
`PyTlsSocket.alpn()` reports the result).
`import "std:web/http_depth";` gives the Go
`ListenAndServeTLS` shape: `HttpsServer<T>` / `web_serve_tls`
dispatches h2 and HTTP/1.1 fallback (client offering only
http/1.1, or no ALPN) through the same `WebApp` — routing,
middleware, CORS, rate limit, auth, sessions, static files
and pprof identical, `ctx.protocol` distinguishes them.
Client: `https_connect(host,port,timeout,cafile,protocols)`
speaks whichever protocol negotiated (`get`/`post`),
`h2_connect_tls` requires h2 (err 2009 otherwise);
verification is always on (cafile `""` = default CA paths,
otherwise that CA bundle; hostname always checked).
Loopback proof in `tests/http_depth.py`: curl `--http2` and
`--http1.1` against the Nox server, Python ssl with/without
ALPN, Nox client both protocols, wrong-CA rejection.
Labelled limits: the TLS accept loop is synchronous, one
connection at a time (like `H2Server`); TLS termination
inside the epoll reactor / reuseport workers is not
claimed, and WebSocket/SSE upgrade over TLS returns 501.
gRPC over the same TLS h2 connection works by construction
(`H2Connection.attach_tls`) but is not separately
interop-tested. HTTP/3/QUIC is assessed in `HTTP3.md` and
**not claimed** (Go's standard library does not ship it
either).

## Proof vs Go

`tests/bench_web.py` (manual, timing): same JSON API in Nox
and Go 1.22 `net/http`, identical responses verified, 32
keep-alive clients, 5 s, loopback, shared box:

| | req/s | p50 | p99 | RSS | RSS@1k idle | size |
|---|---|---|---|---|---|---|
| Nox 1 worker | 7,301 | 2.72 ms | 22.4 ms | 56.6 MiB* | 58.7 MiB | 576 KiB |
| Nox 2 workers | 6,492 | 3.09 ms | 23.9 ms | 61.0 MiB* | 63.3 MiB | 576 KiB |
| Go net/http | 6,563 | 3.20 ms | 28.0 ms | 13.1 MiB | 22.9 MiB | 7,140 KiB |

\* RSS after 36k requests, before worker recycling bound
applied in this run configuration; idle RSS is ~5 MiB/worker
and 1k idle adds ~2 MiB (Go: +10 MiB). Python load generator
is the bottleneck at ~7k req/s for both; treat req/s as
"at least parity under this harness", not a ceiling. Binary
12× smaller. Startup ~51 ms both (harness floor).

## Remainder

TLS termination in the epoll reactor (the 0.91 TLS server
is a synchronous accept loop; use a proxy or one process
per port for concurrent TLS load), WebSocket/SSE over TLS,
HTTP/3/QUIC (assessed, not claimed — HTTP3.md), MySQL live
proof/RSA auth,
Redis live proof/RESP3/cluster/
pub-sub, PG binary format/COPY/LISTEN-NOTIFY/prepared cache/
SCRAM-PLUS, reconnect/backoff, async API, query builder,
deployment examples, static-file 64 MiB read buffer,
long-lived SSE streaming loop, WebSocket fragmentation.
Module cap raised 32 → 64 (web closure is 36 modules).

## Observability endpoints (0.96)

Opt-in `WebApp` flags (default off): `metrics_enabled`
serves `GET /metrics` (Prometheus exposition from the
default registry, bearer auth applies) and records
`http_requests_total` / `http_request_duration_seconds`
auto-metrics; `health_enabled` serves `/healthz`, `/readyz`,
`/livez`, `/startupz` from the default health registry
(auth-exempt); `tracing_enabled` starts a server span per
request with W3C traceparent/baggage propagation in and out;
`slog_access_log` emits a structured JSON access line.
`obs_init(service)` in `std/observability.nx` wires the
defaults. See OBSERVABILITY.md.

## Beat-Go backend tranche (0.111)

Correctness first. The supervisor poll/shutdown loops
drain children into a fresh vector; the old
`swap_remove(0)+push` rotation skipped workers, so
shutdown at workers>=3 waited out full timeouts.
Worker recycle no longer drops keep-alive connections:
thresholds are pid-staggered (+-25%), a recycling worker
signals the framework supervisor (SIGUSR1, pid passed in
`NIX_WEB_SUPERVISOR_PID`; internal protocol, custom
supervisors are never signalled). Worker re-exec is
marked via `NIX_WEB_WORKER=1` environment, not argv, so
strict application arg parsers keep working which spawns the
replacement immediately, the old worker keeps accepting
one-request connections for a 500ms grace, drains the
accept backlog before closing its listener, and marks
draining responses `Connection: close`. `workers=1` with
a recycle limit runs supervised so recycle hands off
instead of the process exiting; direct `web_serve_worker`
still drains and exits. Windows has no signal handoff
(seam returns ENOSYS) and falls back to drain +
respawn-after-exit. SSE handlers queue a finite batch;
since 0.111 that batch frames with `Content-Length` and
keeps the connection alive (close framing only when the
client asked or the worker is draining) — there is still
no long-lived SSE streaming loop.

Hot path, profiler-guided (0.110 profiler, before/after
in the release report): route pattern segments are
precomputed at registration, header lookup is
allocation-free ASCII case-insensitive, JSON children
are stored as copyable canonical text (O(1) access,
direct dumps), dispatch with observability off skips
span/config clones and uses a one-allocation root
context, the Date header is cached per second, reactor
events parse flat without string splits, and reap is
throttled to 25ms. Measured same-contract bench vs Go
1.22.2/PHP 8.3.6 (64 keep-alive, shared box): SSE parity
with Go, ahead on template/rate-limit/WebSocket/DB
create, behind on health/JWT verify/upload/jobs enqueue.
That is not a blanket faster-than-Go claim.

## Durable job queue (0.114)

`std:web/jobs` (`WebJobQueue`, also in the `std:web/web`
facade) is a SQLite-backed durable queue: text payload/result,
one queue object (one connection) per worker process/thread.
`web_jobs_open(path, durable)` creates the `web_jobs` table
with partial indexes over queued rows (by id) and running
rows (by claimed_at). `enqueue` is one INSERT transaction
acknowledged after commit; `claim_batch(limit, now_ms)` flips
up to `limit` queued rows to running in one
`UPDATE ... RETURNING` transaction; `complete_batch` stores
results in one transaction; `requeue`, `get`, `count_status`,
`reclaim_expired(now_ms, lease_ms)` and `checkpoint()` round
out the API. Execution is at-least-once: a crash can leave up
to one claimed batch in `running` until its lease expires.

Checkpoint ownership is the load-bearing detail. Queue
connections set `wal_autocheckpoint=0` and
`journal_size_limit=8388608`; the worker calls `checkpoint()`
(`wal_checkpoint(RESTART)`) periodically, about every 250 ms.
With the default autocheckpoint, multi-connection WAL writers
repeatedly attempted checkpoints whose restart was blocked by
the other connections, so commits copied pages and fsynced on
the enqueue path and the WAL grew without bound — the root
cause of jobs enqueue measuring 0.48x Go / 0.42x Rust in the
0.113 bench while other scenarios were at or ahead. Every
other connection to the same database must also set
`wal_autocheckpoint=0`, or its commits reintroduce the
pathology. Writer waits use the sqlite seam's short-nap busy
handler (`PySqliteConnection.set_busy_timeout`, 250 us naps);
issuing `PRAGMA busy_timeout` replaces it with SQLite's
progressive multi-ms handler.

Durability: `durable=false` is `synchronous=NORMAL` in WAL
(acknowledged jobs survive a process crash; OS crash/power
loss may lose the most recent transactions), `durable=true`
is `synchronous=FULL` (survives power loss, fsync per
commit). Neither mode acknowledges before commit; there is
no async-ack mode. Regression coverage: `tests/web_jobs.py`
(batch claim/complete, disjoint claimants, lease reclaim,
busy timeout, checkpoint/WAL bound, backlog shape).

## Single-process mode: workers=0 (0.116)

The Rust bench model — one process, no supervisor — is now an
explicit opt-in: `config.workers=0` makes
`web_serve_supervised` serve in the current process. No
supervisor is spawned, no worker recycle happens
(`max_requests_per_worker` is ignored in this mode), and
`reuseport` is forced off so a second instance cannot
silently share the port. The mode announces itself on stdout
at startup. Direct `WebServer.serve()` with `workers=0` gets
the same contract (recycle/reuseport disabled there too).
Graceful SIGINT/SIGTERM shutdown still drains in-process
until `shutdown_timeout_ms`. Background work the application
only started in workers (for example a job poller gated on
`web_is_worker()`) must also start when `config.workers==0`,
because the serving process is the main process.

The tradeoff is explicit and is the whole point of the
choice: a handler panic kills the whole process (exit 101,
panic reason/location/backtrace on stderr) and nothing
restarts it, where `workers>=1` isolates the panic to one
worker and the supervisor restarts it. There is also no
recycle to bound legacy-string arena growth, so a
long-lived single-process server owns that growth. In
exchange the deployment pays one copy of the runtime
instead of supervisor + N workers: bench app idle RSS
8.0-8.1 MiB at workers=0 vs 22.1-22.3 MiB at workers=2
(supervisor + 2 workers), minimal hello web app 5.6 vs
17.3 MiB (shared box, contention labelled). The <10 MiB
idle-RSS target is met in this mode. That is still above
the Rust bench reference (4.4 MiB idle); no
blanket faster-than-Rust claim is made.

`workers=1` with `max_requests_per_worker<=0` keeps serving
in-process as before 0.116; `workers=1` with a recycle limit
and `workers>=2` keep the supervised model unchanged.
Negative `workers` is rejected: `web_serve_supervised` and
`WebServer.serve()` return -22 (EINVAL) without serving,
rather than clamping into a mode the operator did not ask
for. Regression coverage: `tests/web_single.py` (no child
processes and serving pid == process pid at workers=0,
recycle limit ignored, panic exits 101 unrestarted, negative
rejected, workers=2 spawn + panic restart and workers=1
recycle supervision unchanged, graceful shutdown in each
mode).
