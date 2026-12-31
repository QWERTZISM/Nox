# Ecosystem proof — Go parity (0.99)

Final item of the Go-parity queue (0.91 net/http → 0.92
context/concurrency → 0.93 database/sql → 0.94 encoding →
0.95 TLS/ACME → 0.96 observability → 0.97 testing → 0.98
tooling → **0.99 ecosystem proof**). The question this item
answers: can the pieces built in 0.91–0.98 compose into one
real backend service that behaves identically to the Go
original and holds up under load?

## What was ported

`examples/ecosystem/` holds the same items API twice:

- **Go** (`go/main.go`, 312 lines): `net/http` server with
  read/write/idle timeouts, hand-rolled mux dispatch,
  middleware (request-id echo, bearer auth, per-status
  metrics), JSON CRUD + aggregate stats over `database/sql`,
  Prometheus-style `/metrics`, `/healthz` probes.
- **Nox** (`Nox/main.nx`, 357 lines): `std/web` routing
  (`:id` params, `*rest` catch-all for the 404/405 split),
  id-based middleware (request-id + bearer auth with
  constant-time compare), `std/sql` over SQLite, observability
  opt-ins for `/metrics` + `/healthz`, the same timeouts,
  supervised 4-worker serving.

Endpoints: `GET /healthz` (open), `GET /metrics` (auth),
`GET/POST /api/items`, `GET/PUT/DELETE /api/items/:id`,
`GET /api/stats`. Validation, error bodies and status codes
are part of the contract.

One asymmetry is itself a finding: Go's standard library
ships `database/sql` but **no SQLite driver**, so the Go
sample vendors a minimal cgo driver over the system
libsqlite3 (`go/sqlite_driver.go`, 301 lines) to build
offline with zero module downloads — production Go would
pull mattn/go-sqlite3 or modernc.org/sqlite from the module
proxy. The Nox twin needs no equivalent file: the SQLite
driver ships in-tree behind `std/sql`. Counting only
application code the port is 312 → 357 lines; counting what
each ecosystem makes you carry, it is 613 → 357.

## Contract proof

`tests/ecosystem.py` (in `make test`) builds both twins,
seeds a fresh database on each, and runs the identical
27-request sequence: auth failures, CRUD, validation errors
(empty name, negative/missing qty, malformed JSON, wrong
types), 404/405 split, request-id echo, metrics auth.
**Status, body bytes, `Content-Type`, `X-Service` and
`X-Request-Id` are byte-identical on all 27.** `/healthz`
and `/metrics` are compared semantically (both report the
db check up; both expose `http_requests_total` counters) —
probe body shape and exposition labels differ by design
(Nox: per method/status + duration histogram + process
collectors; Go sample: per status class + uptime).

Two porting notes the contract forced, recorded honestly:

- Framework error bodies (`json_error`) use Python JSON
  spacing (`{"error": "…"}`), Go's encoder is compact. The
  twin assembles compact bodies with std escaping and does
  auth/404/405 in middleware/catch-all so bytes match.
  A compact-JSON response helper in std/web would remove
  this papercut.
- A `function main()` entry is silently never called
  (top-level code is the entry); the first build exited 0
  serving nothing. For an AI-first language this should be
  a compile-time diagnostic, not a silent no-op. Recorded
  as a remainder, not fixed in this item (compiler
  unchanged in 0.99).

## Load comparison

`examples/ecosystem/load.py`, serialized, one server at a
time, 3 interleaved trials, 32 keep-alive clients, 5 s per
trial, mix 70% get-item / 20% list-of-100 / 10% stats over
a 100-row seeded database. Go 1.22.2, Nox 4 workers.
**Labels:** the client is Python threads on the same
4-core box (GIL ceiling; absolute req/s is client+server),
and the box was contended by parallel work (load average
4.7–6.3 during the run). The comparison is fair — same
client, same mix, interleaved — the ceiling is not the
servers'.

| trial | Go req/s | Nox req/s | Go p50/p99 | Nox p50/p99 |
|---|---|---|---|---|
| 1 | 4,174 | 3,933 | 3.90/53.1 ms | 4.18/53.3 ms |
| 2 | 4,230 | 3,572 | 4.00/49.2 ms | 4.58/54.1 ms |
| 3 | 4,130 | 3,890 | 4.09/49.6 ms | 4.15/53.1 ms |
| **median** | **4,174** | **3,890 (93% of Go)** | | |

Zero errors on both. p99 ≈ 50 ms on both is the contended
client/box, not a server tail (the 0.68 web bench measured
sub-ms p50 uncontended on a simpler endpoint).

| | Go | Nox |
|---|---|---|
| binary size | 7.15 MiB | **2.19 MiB** |
| startup to first `/healthz` 200 | 83–106 ms | **21–22 ms** |
| RSS idle (seeded) | **9.7 MiB** | 37.6 MiB |
| RSS after load | **17.6–18.2 MiB** | 66.8–69.5 MiB |

RSS for Nox sums supervisor + 4 worker processes (shared
pages counted per process), Go is one process; even with
that accounting, Nox memory is the clear loss — per-worker
arena growth is bounded by worker recycling
(`max_requests_per_worker`), but a Go-class RSS is not
claimed. Startup favours Nox partly because schema init is
lazy per worker (first request), while Go creates the
schema before listening; both answer `/healthz` only when
ready to serve the contract.

## Verdict

The 0.91–0.98 pieces compose: one service, byte-identical
behaviour, 93% of Go throughput under a client-capped
contended load test, a third of the binary size, faster
startup, ~4× the resident memory. That closes the
Go-parity queue as scoped. It does **not** make Nox a Go
ecosystem replacement: no third-party module ecosystem,
native Windows/macOS execution still owed, RSS and the
`main()` diagnostic above are open, and the load ceiling
here was the Python client — a native load generator on a
quiet box is the owed follow-up measurement. Not
stable/1.0.
