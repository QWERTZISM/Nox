# `std/sql_conn.nx`

Import: `import "std/sql_conn.nx";` (or the `std:` form where documented in STDLIB.md/NUI.md/WEB.md).

Declarations: 17 top-level, 25 methods.

- `function sqli_count_placeholders` — `function sqli_count_placeholders(sql:string):long long {`
- `function sqli_translate_pg` — `function sqli_translate_pg(sql:string):String {`
- `function sqli_hex_encode` — `function sqli_hex_encode(data:String):String {`
- `function sqli_hex_decode` — `function sqli_hex_decode(data:String):String {`
- `function sqli_pg_type_name` — `function sqli_pg_type_name(oid:long long):String {`
- `function sqli_text_to_value` — `function sqli_text_to_value(text:String,oid:long long) :SqlValue {`
- `function sqli_pg_type_name_str` — `function sqli_pg_type_name_str(oid:long long):string {`
- `function sqli_my_type_name_str` — `function sqli_my_type_name_str(code:long long):string {`
- `function sqli_my_to_value` — `function sqli_my_to_value(text:String,type_code:long long) :SqlValue {`
- `function sqli_convert_pg` — `function sqli_convert_pg(rows:PgRows):SqlRows {`
- `function sqli_convert_my` — `function sqli_convert_my(rows:MySqlRows):SqlRows {`
- `class SqlNativeStmt` — `class SqlNativeStmt {`
- `class SqlConn` — `class SqlConn {`
- `function sqli_valid_ident` — `function sqli_valid_ident(name:string):bool {`
- `function sql_connect` — `function sql_connect(config:SqlConfig) :Result<SqlConn,int> {`
- `function sql_consume_conn` — `function sql_consume_conn(conn:SqlConn):void {`
- `function sql_consume_stmt` — `function sql_consume_stmt(stmt:SqlNativeStmt):void {`

## Methods

- `clone():SqlNativeStmt`
- `driver():String`
- `note_error(code:int, text:String):void`
- `set_timeout_ms(ms:long long):void`
- `ping():Result<long long,int>`
- `query(sql:string,args:Vector<SqlValue>) :Result<SqlRows,int>`
- `query_pg(sql:string, args:Vector<SqlValue>):Result<SqlRows,int>`
- `query_my(sql:string, args:Vector<SqlValue>):Result<SqlRows,int>`
- `query_lite(sql:string, args:Vector<SqlValue>):Result<SqlRows,int>`
- `exec(sql:string,args:Vector<SqlValue>) :Result<SqlResult,int>`
- `query_ctx(ctx:Context,sql:string, args:Vector<SqlValue>):Result<SqlRows,int>`
- `exec_ctx(ctx:Context,sql:string, args:Vector<SqlValue>):Result<SqlResult,int>`
- `ping_ctx(ctx:Context) :Result<long long,int>`
- `prepare(sql:string) :Result<SqlNativeStmt,int>`
- `query_prepared(stmt:SqlNativeStmt, args:Vector<SqlValue>):Result<SqlRows,int>`
- `exec_prepared(stmt:SqlNativeStmt, args:Vector<SqlValue>):Result<SqlResult,int>`
- `close_prepared(stmt:SqlNativeStmt) :void`
- `begin():Result<long long,int>`
- `begin_isolation(level:string) :Result<long long,int>`
- `commit():Result<long long,int>`
- `rollback():Result<long long,int>`
- `savepoint(name:string) :Result<long long,int>`
- `rollback_to(name:string) :Result<long long,int>`
- `release_savepoint(name:string) :Result<long long,int>`
- `close():void`
