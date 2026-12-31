# `std/nx/sqlite3.nx`

Import: `import "std/nx/sqlite3.nx";` (or the `std:` form where documented in STDLIB.md/NUI.md/WEB.md).

Declarations: 12 top-level, 26 methods.

- `class PySqlValue` — `class PySqlValue {`
- `function sqlite_null` — `function sqlite_null():PySqlValue {`
- `function sqlite_int` — `function sqlite_int(value:long long):PySqlValue {`
- `function sqlite_double` — `function sqlite_double(value:double):PySqlValue {`
- `function sqlite_text` — `function sqlite_text(value:string):PySqlValue {`
- `function sqlite_blob` — `function sqlite_blob(value:String):PySqlValue {`
- `function pyi2_sqlite_bind` — `function pyi2_sqlite_bind(stmt:int,params:Vector<PySqlValue>):Result<long long,int> {`
- `class PySqliteCursor` — `class PySqliteCursor {`
- `class PySqliteConnection` — `class PySqliteConnection {`
- `function sqlite_connect` — `function sqlite_connect(path:string):Result<PySqliteConnection,int> {`
- `function sqlite_memory` — `function sqlite_memory():Result<PySqliteConnection,int> {`
- `function sqlite_sqlite_version` — `function sqlite_sqlite_version():String {`

## Methods

- `clone():PySqlValue`
- `is_null():bool`
- `as_int():Result<long long,int>`
- `as_double():Result<double,int>`
- `as_text():Result<String,int>`
- `description():Vector<String>`
- `close():void`
- `execute(sql:string, params:Vector<PySqlValue>):Result<long long,int>`
- `fetchone():Result<Option<Vector<PySqlValue>>,int>`
- `fetchmany(count:long long):Result<Vector<Vector<PySqlValue>>,int>`
- `fetchall():Result<Vector<Vector<PySqlValue>>,int>`
- `rowcount():long long`
- `lastrowid():long long`
- `in_transaction():bool`
- `last_error():String`
- `total_changes():long long`
- `set_busy_timeout(ms:long long):Result<long long,int>`
- `cursor():PySqliteCursor`
- `execute(sql:string, params:Vector<PySqlValue>):Result<PySqliteCursor,int>`
- `execute_dml(sql:string, params:Vector<PySqlValue>):Result<long long,int>`
- `executemany(sql:string, rows:Vector<Vector<PySqlValue>>):Result<long long,int>`
- `executescript(script:string):Result<long long,int>`
- `begin():Result<long long,int>`
- `commit():Result<long long,int>`
- `rollback():Result<long long,int>`
- `close():void`
