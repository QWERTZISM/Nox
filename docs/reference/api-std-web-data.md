# `std/web/data.nx`

Import: `import "std/web/data.nx";` (or the `std:` form where documented in STDLIB.md/NUI.md/WEB.md).

Declarations: 23 top-level, 47 methods.

- `class DbConn` — `class DbConn {`
- `function db_connect` — `function db_connect(host:string,port:long long, timeout_ms:long long):Result<DbConn,int> {`
- `function db_u32` — `function db_u32(data:String,at:long long):long long {`
- `function db_u32_bytes` — `function db_u32_bytes(value:long long):String {`
- `function db_u16_bytes` — `function db_u16_bytes(value:long long):String {`
- `function db_cstring` — `function db_cstring(data:String,at:long long):String {`
- `class RedisValue` — `class RedisValue {`
- `function redis_encode` — `function redis_encode(args:Vector<string>):String {`
- `class RedisClient` — `class RedisClient {`
- `function redis_connect` — `function redis_connect(host:string,port:long long, timeout_ms:long long):Result<RedisClient,int> {`
- `function redis_connect_tls` — `function redis_connect_tls(host:string,port:long long, timeout_ms:long long):Result<RedisClient,int> {`
- `class PgRows` — `class PgRows {`
- `class PgClient` — `class PgClient {`
- `function pg_error_text` — `function pg_error_text(message:String):String {`
- `function pg_affected` — `function pg_affected(tag:String):long long {`
- `function pg_scram_field` — `function pg_scram_field(text:String,key:string):String {`
- `function pg_xor` — `function pg_xor(a:String,b:String):String {`
- `function pg_connect` — `function pg_connect(host:string,port:long long,user:string, database:string,password:string, timeout_ms:long long):Result<PgClient,int> {`
- `function pg_connect_tls` — `function pg_connect_tls(host:string,port:long long,user:string, database:string,password:string, timeout_ms:long long):Result<PgClient,int> {`
- `class PgPool` — `class PgPool {`
- `function pg_consume_client` — `function pg_consume_client(client:PgClient):void {`
- `function pg_consume_rows` — `function pg_consume_rows(rows:PgRows):void {`
- `function pg_migrate` — `function pg_migrate(client:PgClient,versions:Vector<string>, statements:Vector<string>):Result<long long,int> {`

## Methods

- `from_socket(sock:PySocket):DbConn`
- `from_tls(sock:PyTlsSocket):DbConn`
- `take_plain():Option<PySocket>`
- `sendall(data:String):Result<long long,int>`
- `recv_exactly(n:long long):Result<String,int>`
- `recv_line(limit:long long):Result<String,int>`
- `close():void`
- `set_timeout_ms(ms:long long) :Result<long long,int>`
- `command(args:Vector<string>):Result<RedisValue,int>`
- `command_ctx(ctx:Context, args:Vector<string>):Result<RedisValue,int>`
- `pipeline( commands:Vector<string>):Result<Vector<string>,int>`
- `read_value():Result<RedisValue,int>`
- `ping():Result<RedisValue,int>`
- `auth(password:string):Result<RedisValue,int>`
- `select_db(db:long long):Result<RedisValue,int>`
- `set(key:string,value:string):Result<RedisValue,int>`
- `set_ex(key:string,value:string, seconds:long long):Result<RedisValue,int>`
- `get(key:string):Result<RedisValue,int>`
- `del(key:string):Result<RedisValue,int>`
- `incr(key:string):Result<RedisValue,int>`
- `expire(key:string, seconds:long long):Result<RedisValue,int>`
- `hset(key:string,field:string, value:string):Result<RedisValue,int>`
- `hget(key:string, field:string):Result<RedisValue,int>`
- `close():void`
- `row_count():long long`
- `cell(row:long long, col:long long):Option<String>`
- `send_message(kind:unsigned char, payload:String):Result<long long,int>`
- `read_message():Result<String,int>`
- `startup(user:string,database:string, password:string):Result<long long,int>`
- `handle_auth(auth:long long,message:String, user:string, password:string):Result<long long,int>`
- `scram(password:string):Result<long long,int>`
- `query(sql:string):Result<PgRows,int>`
- `query_ctx(ctx:Context,sql:string ):Result<PgRows,int>`
- `execute_ctx(ctx:Context,sql:string ):Result<long long,int>`
- `query_params(sql:string,params:Vector<string>, nulls:Vector<long long>):Result<PgRows,int>`
- `prepare_named(name:string,sql:string) :Result<long long,int>`
- `query_named(name:string, params:Vector<string>, nulls:Vector<long long>):Result<PgRows,int>`
- `close_named(name:string):void`
- `read_rows():Result<PgRows,int>`
- `execute(sql:string):Result<long long,int>`
- `begin():Result<long long,int>`
- `commit():Result<long long,int>`
- `rollback():Result<long long,int>`
- `close():void`
- `checkout():Result<PgClient,int>`
- `checkout_ctx(ctx:Context ):Result<PgClient,int>`
- `checkin(client:PgClient):void`
