# One SQL surface for three databases (0.93)

## The problem

Your service runs PostgreSQL in production, SQLite in
tests, and maybe MySQL somewhere in between. Each wire
client has its own shape: different placeholders (`$1`
vs `?`), different row types, different pools. Go solves
this with `database/sql`: one `DB` pool, one `Rows`
iterator, drivers behind an interface. Nox 0.93 has the
same shape in `std:sql`.

## Why this feature exists

Application code should say `db.query(sql, args)` once.
The pool owns connection limits, lifetimes and waiting;
transactions own one connection; prepared statements are
validated once and reused; migrations are versioned,
checksummed and transactional. Arguments are bound by
the wire layer, never interpolated into SQL text.

## What breaks without it

Every call site grows driver branches, pools leak or
oversubscribe the server, NULL handling becomes folklore,
and schema changes are applied by hand in whatever order
someone remembers. Typed scanning (`scan_int`,
`scan_null_text`) makes NULL and type errors explicit
values (err 2001/2002) instead of silent zeroes.

## Try it

```Nox
import "std/sql.nx";
let db_r=sql_open("sqlite",":memory:");
let db=db_r.take();
let _made=db.exec(
    "CREATE TABLE users(id INTEGER PRIMARY KEY, name TEXT)",
    sql_args());
let args=sql_args();
args.push(sql_int(1));
args.push(sql_text("ada"));
let _inserted=db.exec("INSERT INTO users VALUES(?,?)",
                     move args);
let query_args=sql_args();
query_args.push(sql_int(1));
let row_r=db.query_row(
    "SELECT name FROM users WHERE id=?",move query_args);
let row=row_r.take();
let name=row.scan_text(0);
let text=name.take();
print(text.to_string());
db.close();
```

```output
ada
```

Swap the driver and DSN —
`sql_open("postgres","postgres://user:pass@host/app")` or
`sql_open("mysql","mysql://user:pass@host/app")` — and
the rest of the program is unchanged. Placeholders are
always `?`; PostgreSQL translation to `$1..$n` happens
inside. See DATABASE.md for pool limits
(`set_max_open_conns`, lifetimes, `stats()`),
transactions with savepoints, context forms
(`query_context`, err 1004/1005) and migrations
(`migrate_up`/`migrate_down`/`migrate_status`).

## Exercise

Add a second user inside a transaction, roll it back,
and print `SELECT COUNT(*)`. Then commit instead and
check `db.stats()` — `open`, `idle` and `queries` should
tell the pool's story. Finally set
`db.set_max_open_conns(1)`, hold `db.conn()`, and query
with `set_wait_timeout_ms(50)` to meet err 2004.

## Common mistake

Scanning NULL into a non-null target, or building SQL by
string concatenation. The first is err 2001 — use
`scan_null_text` and check `valid`. The second is how
injection happens; always pass values as `sql_args()`
and let the driver bind them. A related trap: SQLite
`:memory:` with several pooled connections is several
databases, so the pool forces `max_open=1` there.
