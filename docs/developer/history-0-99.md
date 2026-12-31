# 0.99 — ecosystem proof (Go parity, final item)

Why: 0.91–0.98 closed the Go backend and tooling surfaces
item by item; the queue's last item proves composition —
one real service using all of it at once, measured against
the Go original instead of against a checklist.

How: `examples/ecosystem/` carries the same items API in
Go (net/http, middleware, database/sql/SQLite, metrics,
health; 312 lines plus a 301-line vendored cgo SQLite
driver, because Go stdlib ships no SQLite driver and the
sample must build offline) and in Nox (std/web routing +
id-based middleware auth, std/sql/SQLite in-tree,
observability opt-ins, supervised workers; 357 lines).
`tests/ecosystem.py` gates the identical 27-request
contract byte-for-byte (health/metrics semantic);
`examples/ecosystem/load.py` is the manual serialized load
comparison. Compiler unchanged; ECOSYSTEM.md is the report.

Measured: contract 58 checks PASS with Go present;
load median Nox 3,890 req/s vs Go 4,174 (93%) under a
Python-thread client ceiling on a contended 4-core box,
zero errors; binary 2.19 vs 7.15 MiB; startup 21–22 vs
83–106 ms; RSS 37.6/66.8–69.5 MiB (supervisor+4 workers
summed) vs Go 9.7/17.6–18.2 MiB — memory is the recorded
loss. Papercuts found and recorded, not hidden: compact
JSON bodies need manual assembly in std/web, and
`function main()` is silently never called (owed
diagnostic). Go-parity queue 0.91–0.99 complete as scoped;
not stable/1.0, native Windows/macOS smoke still owed.
