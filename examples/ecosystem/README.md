# Ecosystem proof — one API, Go and Nox (0.99)

The same representative backend service written twice:

- `go/` — Go `net/http` JSON API: hand-rolled mux dispatch,
  middleware (request-id, bearer auth, metrics), `database/sql`
  over SQLite, Prometheus-style `/metrics`, `/healthz` probes,
  server timeouts. Go's standard library ships no SQLite
  driver, so `go/sqlite_driver.go` vendors a minimal cgo
  driver over the system `libsqlite3` to keep the sample
  buildable offline with zero module downloads; production
  Go would use mattn/go-sqlite3 or modernc.org/sqlite.
- `Nox/` — the Nox twin as an `nx` project: `std/web` routing
  with id-based middleware (request-id + bearer auth),
  `std/sql` over SQLite (driver in-tree), observability
  `/metrics` + `/healthz` opt-ins, the same timeouts.

API (both, byte-identical responses):

```
GET    /healthz          open probe
GET    /metrics          bearer auth, Prometheus text
GET    /api/items        list
POST   /api/items        {"name": "...", "qty": n} -> 201
GET    /api/items/:id
PUT    /api/items/:id
DELETE /api/items/:id
GET    /api/stats        {"count": n, "total_qty": m}
```

Run either with `<port> <db-path> <token>` (Nox takes an
optional worker count, default 4):

```
cd go && go build -o /tmp/eco-go . && /tmp/eco-go 8080 /tmp/eco.db secret
cd Nox && ../../../nx build && build/ecosystem 8080 /tmp/eco.db secret 4
```

Proof: `tests/ecosystem.py` (in `make test`) runs the
identical 27-request contract against both and compares
status, body bytes and headers; `load.py` is the manual,
serialized load comparison. Results and honest limits:
[ECOSYSTEM.md](../../ECOSYSTEM.md).
