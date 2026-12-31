# `std/sql.nx`

Import: `import "std/sql.nx";` (or the `std:` form where documented in STDLIB.md/NUI.md/WEB.md).

Declarations: 8 top-level, 61 methods.

- `class SqlStmt` — `class SqlStmt {`
- `class SqlTx` — `class SqlTx {`
- `class SqlDB` — `class SqlDB {`
- `function sql_open` — `function sql_open(driver:string,dsn:string) :Result<SqlDB,int> {`
- `function sql_open_config` — `function sql_open_config(config:SqlConfig) :Result<SqlDB,int> {`
- `function sql_consume_db` — `function sql_consume_db(db:SqlDB):void {`
- `function sql_consume_tx` — `function sql_consume_tx(tx:SqlTx):void {`
- `function sql_consume_stmt_value` — `function sql_consume_stmt_value(stmt:SqlStmt):void {`

## Methods

- `clone():SqlStmt`
- `close():void`
- `query(sql:string,args:Vector<SqlValue>) :Result<SqlRows,int>`
- `query_ctx(ctx:Context,sql:string, args:Vector<SqlValue>):Result<SqlRows,int>`
- `exec(sql:string,args:Vector<SqlValue>) :Result<SqlResult,int>`
- `exec_ctx(ctx:Context,sql:string, args:Vector<SqlValue>):Result<SqlResult,int>`
- `query_row(sql:string, args:Vector<SqlValue>):Result<SqlRow,int>`
- `savepoint(name:string) :Result<long long,int>`
- `rollback_to(name:string) :Result<long long,int>`
- `release_savepoint(name:string) :Result<long long,int>`
- `commit():Result<long long,int>`
- `rollback():Result<long long,int>`
- `apply_defaults():void`
- `driver_name():String`
- `driver_name_text():string`
- `set_max_open_conns(n:long long):void`
- `set_max_idle_conns(n:long long):void`
- `set_conn_max_lifetime_ms( ms:long long):void`
- `set_conn_max_idle_time_ms( ms:long long):void`
- `set_wait_timeout_ms(ms:long long):void`
- `reap_idle():void`
- `checkout_ctx(ctx:Context, has_ctx:bool):Result<SqlConn,int>`
- `checkin(conn:SqlConn):void`
- `discard(conn:SqlConn):void`
- `conn():Result<SqlConn,int>`
- `conn_ctx(ctx:Context) :Result<SqlConn,int>`
- `release_conn(conn:SqlConn):void`
- `discard_conn(conn:SqlConn):void`
- `query(sql:string,args:Vector<SqlValue>) :Result<SqlRows,int>`
- `query_context(ctx:Context,sql:string, args:Vector<SqlValue>):Result<SqlRows,int>`
- `query_ctx(ctx:Context,has_ctx:bool, sql:string,args:Vector<SqlValue>) :Result<SqlRows,int>`
- `exec(sql:string,args:Vector<SqlValue>) :Result<SqlResult,int>`
- `exec_context(ctx:Context,sql:string, args:Vector<SqlValue>):Result<SqlResult,int>`
- `exec_ctx(ctx:Context,has_ctx:bool, sql:string,args:Vector<SqlValue>) :Result<SqlResult,int>`
- `query_row(sql:string, args:Vector<SqlValue>):Result<SqlRow,int>`
- `query_row_context(ctx:Context, sql:string,args:Vector<SqlValue>) :Result<SqlRow,int>`
- `ping():Result<long long,int>`
- `ping_context(ctx:Context) :Result<long long,int>`
- `begin():Result<SqlTx,int>`
- `begin_context(ctx:Context) :Result<SqlTx,int>`
- `begin_isolation(level:string) :Result<SqlTx,int>`
- `begin_ctx(ctx:Context,has_ctx:bool, level:string):Result<SqlTx,int>`
- `commit_tx(tx:SqlTx) :Result<long long,int>`
- `rollback_tx(tx:SqlTx) :Result<long long,int>`
- `prepare(sql:string) :Result<SqlStmt,int>`
- `prepare_context(ctx:Context, sql:string):Result<SqlStmt,int>`
- `prepare_ctx(ctx:Context,has_ctx:bool, sql:string):Result<SqlStmt,int>`
- `query_prepared(stmt:SqlStmt, args:Vector<SqlValue>):Result<SqlRows,int>`
- `query_prepared_context(ctx:Context, stmt:SqlStmt,args:Vector<SqlValue>) :Result<SqlRows,int>`
- `query_prepared_ctx(ctx:Context, has_ctx:bool,stmt:SqlStmt, args:Vector<SqlValue>):Result<SqlRows,int>`
- `exec_prepared(stmt:SqlStmt, args:Vector<SqlValue>):Result<SqlResult,int>`
- `exec_prepared_context(ctx:Context, stmt:SqlStmt,args:Vector<SqlValue>) :Result<SqlResult,int>`
- `migrate_ensure() :Result<long long,int>`
- `migrate_applied() :Result<SqliApplied,int>`
- `migrate_status( migrations:Vector<SqlMigration>) :Result<Vector<SqlMigrationStatus>,int>`
- `migrate_up( migrations:Vector<SqlMigration>) :Result<long long,int>`
- `migrate_to( migrations:Vector<SqlMigration>, target:long long):Result<long long,int>`
- `migrate_down( migrations:Vector<SqlMigration>, steps:long long):Result<long long,int>`
- `migrate_version() :Result<long long,int>`
- `stats():SqlStats`
- `close():void`
