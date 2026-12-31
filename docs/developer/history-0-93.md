# 0.93 — database/sql (Go parity)

Why: 0.91 closed net/http depth, 0.92 context
propagation; the next Go backend pillar is
`database/sql` — one pool/Tx/Stmt surface over drivers,
instead of three wire clients with three shapes.

How: `std/sql_types.nx` (typed `SqlValue` union in place
of Go's `any`, materialized `SqlRows`/`SqlRow` with
typed + nullable scans, `SqlConfig`/DSN parsing,
`SqlStats`), `std/sql_conn.nx` (tagged-union `SqlConn`
dispatching to the existing PostgreSQL/MySQL/SQLite wire
clients; unified `?` placeholders translated to `$n` for
PostgreSQL outside quotes; context forms with socket
timeout = remaining and discard-on-context-error;
native prepared statements — PostgreSQL named statements
added to `std/web/data.nx` plus type-OID capture in
`PgRows`, MySQL `COM_STMT_PREPARE`, SQLite re-prepare),
`std/sql.nx` (`SqlDB` pool with max open/idle, lifetimes,
idle-time, wait timeout and full stats; `SqlTx` owning
its connection with savepoints and isolation levels;
`SqlStmt` validated value; migrations as `SqlDB`
methods), `std/sql_migrate.nx` (migration types,
SHA-256 checksums, `_nix_schema_migrations`
bookkeeping, up/down/to/status/version, each migration
transactional with its bookkeeping row).

Ownership divergences are labelled, not hidden: values
move, so Tx/Stmt are not shared handles
(`db.commit_tx(tx)`, `stmt.clone()` per prepared
execution, per-exec native prepare with no
cross-connection cache), rows are materialized, SQLite
context checks are before/after (no interrupt seam),
SQLite `:memory:` forces `max_open=1`, PostgreSQL
`last_insert_id` is 0 (use `RETURNING`).

Proof: `tests/database_sql.py` runs one program shape
live against all three drivers (SQLite always;
PostgreSQL via system `initdb` as the postgres user;
MariaDB via a user-local `apt-get download` + `dpkg -x`
extraction, no install) plus pool-wait/DSN/checksum
checks; a server that cannot be obtained is a printed
SKIP. Handbook ch29, DATABASE.md, reference regenerated.
The deprecated `std:py/` alias is extended one release
and removed after 0.93. Not stable/1.0.
