# profile-service

One runnable Nox profile application (local only, Nox Bootstrap
0.122.0): a bounded-concurrency HTTP service plus its client in
one binary. It exercises bounded workers, bounded connections with
503 backpressure, connection churn, client deadlines, graceful
SIGTERM shutdown with in-flight drain, and resource cleanup
(port/slots released). Modelled on `projects/web-api/main.nx`
(`std:web/web`, `WebApp`, supervised workers); signatures checked
against `std/web/server.nx`, `std/web/supervisor.nx`,
`std/nx/http_client.nx`, `std/context.nx` and
`tests/context_concurrency.py` before use.

Files:

- `main.nx` — server + mode dispatch. Routes: `GET /health`,
  `GET /work?ms=N` (bounded synthetic latency, N clamped 0..2000;
  sleeping blocks that worker's reactor — handlers are synchronous,
  that is the documented model), `GET /echo/:id`.
- `src/client.nx` — client modes `load` / `deadline` / `hold`
  (imported by `main.nx`; local imports must live under `src/`).
- `nix.toml`, `nix.lock` — project manifest/lock (0 dependencies).
- `build/profile-service` — built binary (940,888 bytes at last build).

## Build (verified)

From this directory:

```sh
../../nx lock          # only if nix.lock is missing/stale
../../nx build --locked
```

prints the path to `build/profile-service` (14–25 s on this shared
machine). The bare driver does **not** build this project:
`../../nxc-self build main.nx` fails with
`std/web/web.nx:1:1: error: unreadable module or exceeds 4 MiB
combined source`, because `std:` resolves against the entry file's
directory and only `nx build` stages `std/` for the project main.
That is also why the client is a mode of the same binary instead of
a second bare-driver binary.

## Run (verified on loopback, 27 Dec 2026)

Server: `./build/profile-service [port] [workers] [max_connections]`
(defaults 18080, 2, 16; loopback only). Workers >= 2 are supervised
SO_REUSEPORT processes; 1 (recycle disabled here) and 0 serve
in-process. Client modes take the port explicitly.

```sh
./build/profile-service 18081 2 16 &          # supervisor + 2 workers
./build/profile-service load 18081 200 /health
# 4 parallel clients = bounded-concurrency load (one client is
# deliberately sequential, fresh connection per request = churn)
for i in 1 2 3 4; do ./build/profile-service load 18081 100 /health & done; wait
./build/profile-service deadline 18081 18099  # 18099 must be a dead port
sleep 1                                       # let slow handlers finish
./build/profile-service load 18081 1 '/work?ms=800' &
sleep 0.2; kill -TERM %1                      # graceful shutdown mid-request
./build/profile-service load 18081 1 /health  # expect failure: port released
```

Backpressure (separate run, 1 worker so the bound is exact —
`max_connections` is per worker):

```sh
./build/profile-service 18082 1 4 &
./build/profile-service hold 18082 4
kill -TERM %1
```

## Verified outputs (exact, this machine, parallel work running)

Latency numbers are **contention-labelled**: other chats' work was
running on the shared VM, so treat them as shape, not benchmarks.

```
load port 18081 path /health count 200 ok 200 errors 0 status503 0 other_status 0 wall_ms 19 p50_us 63 p95_us 112 max_us 559
load port 18081 path /health count 100 ok 100 errors 0 status503 0 other_status 0 wall_ms 30 p50_us 145 p95_us 348 max_us 4416   (x4 parallel clients, all exit 0)
deadline slow err 1005 elapsed_ms 264 (60ms ctx vs 400ms handler)
deadline dead-port err 111 elapsed_ms 0
load port 18081 path /work?ms=800 count 1 ok 1 errors 0 ... wall_ms 800   (SIGTERM sent 200ms in; request still completed)
server exit=0 shutdown_ms=805
profile-service exit 0        (x3: supervisor + 2 workers)
load port 18081 path /health count 1 ok 0 errors 1 ...   (after shutdown; exit 1, port released)
hold opened 4 probe_status 503 (503 expected when count>=max_connections, 1 worker)
hold after-close probe_status 200 (200 expected: slots released)
load port 18084 path /nope count 3 ok 0 errors 0 status503 0 other_status 3   (404s; exit 1)
./build/profile-service bogus   -> usage line, exit 2
second instance on a bound port (workers=0) -> profile-service exit -98, process exit 158
```

## What is proven vs documented

Proven by the runs above:

- **Bounded concurrency**: at most `workers` handlers run at once
  (synchronous handler per worker process); 4 parallel clients x 100
  churn requests all succeeded against 2 workers.
- **Backpressure by rejection**: with `max_connections=4` (1 worker),
  4 held idle connections make the next request get **503**; after
  closing them the next request gets **200** (slots released). There
  is no application queue; excess connections are rejected, not
  queued unboundedly. Connections beyond the handler bound wait in
  the reactor/listen backlog (backlog 4096 in `std/web/server.nx`).
- **Graceful shutdown**: SIGTERM to the supervisor forwards to
  workers, stops accepting, drains the in-flight 800 ms request to a
  200, exits 0, releases the port; no hang (shutdown bounded by
  `shutdown_timeout_ms=3000`). Also verified for workers=0 and 1.
  One earlier drain attempt failed when the request landed on a
  worker still running a leftover 400 ms handler from the deadline
  test — hence the `sleep 1` above; a request queued behind a busy
  synchronous handler is not protected the same way.
- **Deadlines**: a 60 ms context deadline against a 400 ms handler
  fails with err **1005** (deadline) and a dead port fails with err
  **111** (refused), neither hangs. **Gap**: the deadline error
  surfaced after ~264–268 ms elapsed (3 repeats), not at 60 ms —
  enforcement granularity is coarse (~200 ms reactor/timeout tick);
  the deadline bounds the wait, it does not fire precisely.
- **Cleanup**: held connections closed explicitly, probe recovers;
  server exit releases the port (subsequent load fails, exit 1);
  no orphan processes after SIGTERM.

Documented from `std/web/server.nx` / `supervisor.nx`, not separately
proven here: read-header/read/write/idle timeouts (set to 5 s here),
keep-alive cap 100, second signal forces immediate exit,
`shutdown_timeout_ms=0` drains without a deadline, worker panic
isolation/restart under the supervisor, recycle (disabled here via
`max_requests_per_worker=0` so workers don't restart mid-profile).

Failure cases: unknown path -> 404 counted as `other_status`, load
exits 1; any error/503 in `load` exits 1; bad mode word exits 2;
bound port exits non-zero (-98 / 158); `deadline`/`hold` exit 1 if
the expected failure/503-then-200 is not observed.
