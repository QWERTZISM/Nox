# Nox database/sql — unified SQL pool (0.93.0-dev)

Go `database/sql` parity over the existing wire clients:
PostgreSQL (`std/web/data.nx`), MySQL/MariaDB
(`std/web/mysql.nx`) and SQLite (`std/nx/sqlite3.nx`)
behind one surface. Import `std:sql` (pool/Tx/Stmt/
migrations); types are in `std:sql_types`, the driver
connection in `std:sql_conn`, migration types in
`std:sql_migrate`.

```Nox
import "std/sql.nx";
let db_r=sql_open("postgres",
    "postgres://user:pass@127.0.0.1:5432/app?sslmode=require");
let db=db_r.take();
db.set_max_open_conns(16);
db.set_max_idle_conns(4);
db.set_conn_max_lifetime_ms(3600000);
let args=sql_args();
args.push(sql_int(42));
let rows_r=db.query("SELECT name FROM users WHERE id=?",
                    move args);
let rows=rows_r.take();
while rows.next() {
    let name=rows.scan_text(0);
    let text=name.take();
    print(text.to_string());
}
db.close();
```

## Drivers and DSN

`sql_drivers()` is `postgres`, `mysql`, `sqlite`
(aliases `postgresql`/`pgx`/`pq`, `mariadb`, `sqlite3`).
`sql_open(driver,dsn)` is lazy like Go: it validates the
driver/config and connects on first use or `ping()`.
`sql_open_config(SqlConfig)` is the typed form;
`sql_parse_dsn` exposes parsing.

- `postgres://user:pass@host:port/db?sslmode=disable|require&connect_timeout_ms=N`
- `mysql://user:pass@host:port/db?tls=true|false&connect_timeout_ms=N`
- SQLite: a file path, `:memory:`, or `sqlite://path`.

Percent-decoding applies to user/password/database.
Unknown driver is err 2000, bad DSN 2005. SQLite
`:memory:` forces `max_open=1` (each connection would be
a separate database — a labelled divergence from Go,
where the same footgun is the caller's problem).

## Values, rows, scanning

Go's `driver.Value` is `any`; Nox has no `any`, so
arguments and cells are the typed `SqlValue` union:
`sql_null()`, `sql_int`, `sql_double`, `sql_bool`,
`sql_text`, `sql_blob`, collected with `sql_args()` and
`push`. Arguments are always bound by the wire layer,
never interpolated. Placeholders are unified `?`;
PostgreSQL translation rewrites `?` outside single quotes
to `$1..$n` (native `$n` also passes through). A
placeholder/argument count mismatch is err 2010.

`SqlRows` is materialized by the driver layer (the wire
clients read whole result sets) with the Go iteration
shape: `next()`, `scan_int/double/bool/text/blob(col)`,
`scan_*_name(name)`, `scan_null_*` (Go `sql.Null*`:
`SqlNullInt` etc. with `valid`/`value`), `columns` via
`column_count/column_name/column_type/column_index`,
`row_count()`, `err()`, `close()`. `query_row` returns a
`SqlRow` with the same scans, or err 2007 (Go
`sql.ErrNoRows`). NULL scanned into a non-null target is
err 2001; an unconvertible value is 2002. Conversions
follow Go's `convertAssign` where Nox types allow
(int/double/bool/text parsing; blob and text interchange
as bytes). Column types are driver-reported: PostgreSQL
type OIDs (numeric stays exact text, bytea decodes from
hex), MySQL type codes, SQLite `any` (values are typed
per cell). `SqlResult` carries `rows_affected` and
`last_insert_id` (MySQL/SQLite; PostgreSQL reports 0 —
use `RETURNING`, as with Go's pq).

## Pool

`SqlDB` owns the pool. `set_max_open_conns` (0 =
unlimited), `set_max_idle_conns` (default 2),
`set_conn_max_lifetime_ms`, `set_conn_max_idle_time_ms`,
`set_wait_timeout_ms` (0 = wait for a context deadline
or forever, Go's blocking shape; expiry is err 2004).
Idle connections are ping-validated on checkout and
reaped on checkout/checkin/`stats()`. `stats()` returns
`SqlStats`: max_open/open/in_use/idle, wait_count,
wait_duration_ms, max_idle_closed,
max_idle_time_closed, max_lifetime_closed, open_errors,
queries, execs. `conn()`/`conn_ctx(ctx)` check out a
single `SqlConn` (Go `DB.Conn`); `release_conn` returns
it, `discard_conn` closes it. `close()` closes idle
connections; later use is err 2003, and in-use
connections are closed on release.

Ownership divergence, labelled: Go's `DB`/`Tx`/`Stmt`
are shared handles; Nox values move. `SqlDB` methods
borrow the pool; a `SqlTx` owns its connection and
`db.commit_tx(tx)` / `db.rollback_tx(tx)` return it to
the pool (`tx.commit()` standalone closes it instead;
dropping a live Tx rolls back and closes). A `SqlStmt`
is a validated SQL value: pass `stmt.clone()` to
`db.query_prepared`/`exec_prepared` to reuse it;
execution native-prepares on the checked-out connection
(PostgreSQL named statement, MySQL `COM_STMT_PREPARE`,
SQLite re-prepare) and closes it — there is no
cross-connection statement cache. `SqlConn.prepare`
gives a native handle for repeated use on one
connection (pass `native.clone()` per execution,
`close_prepared` the original).

## Transactions and context

`begin()`, `begin_context(ctx)`,
`begin_isolation(level)` with `read committed`,
`read uncommitted`, `repeatable read`, `serializable`
(PostgreSQL `BEGIN ISOLATION LEVEL`, MySQL `SET
TRANSACTION`, SQLite `BEGIN IMMEDIATE` for serializable;
other levels are err 2005). Tx `query/exec/query_row`
plus `_context` forms, `savepoint`/`rollback_to`/
`release_savepoint` (identifiers validated). Using a
finished Tx is err 2008.

Context forms (`query_context`, `exec_context`,
`query_row_context`, `ping_context`, `begin_context`,
`prepare_context`, `conn_ctx`, Tx `_context`): a
pre-cancelled context fails before the wire with err
1004 (cancelled) / 1005 (deadline), the 0.92 codes.
PostgreSQL/MySQL socket timeout becomes the context
remaining time; on a context error the connection is
discarded, never pooled (a late reply may arrive).
SQLite checks the context before/after only — the seam
has no interrupt/progress handler, so a long SQLite
statement is not interrupted (labelled).

## Migrations

`SqlMigration(version,name,up,down)` values in ascending
version order; `db.migrate_up`, `db.migrate_to(target)`,
`db.migrate_down(steps)`, `db.migrate_status`,
`db.migrate_version`. Each migration runs in its own
transaction with its bookkeeping row in
`_nix_schema_migrations(version,name,checksum,
applied_at_ms)`; the checksum is SHA-256 over
`version|name|up|down`. Changing an applied migration,
out-of-order/duplicate versions, or rolling back a
migration with empty `down` is err 2006. MySQL DDL
implicitly commits (server semantics): the bookkeeping
row still lands after the DDL, but a mid-migration
failure there cannot roll the DDL back.

## Proof and limits

`tests/database_sql.py` runs one program shape against
all three drivers live: SQLite always; PostgreSQL when
`initdb`/`pg_ctl` are found; MySQL/MariaDB when a
`mariadbd`/`mysqld` is found (including a user-local
`apt-get download` + `dpkg -x` extraction). A server that
cannot be obtained is a printed SKIP, never a fake claim;
the wire clients keep their fake-server suites
(`tests/web.py`, `tests/mysql.py`). Limits: result sets
are materialized (no streaming cursor), no
`driver.Valuer`/`Scanner` user types, no named
parameters, PostgreSQL binary format/COPY and MySQL
multi-result sets remain wire-layer remainders (WEB.md).
Not stable/1.0.
