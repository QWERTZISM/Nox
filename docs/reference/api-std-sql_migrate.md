# `std/sql_migrate.nx`

Import: `import "std/sql_migrate.nx";` (or the `std:` form where documented in STDLIB.md/NUI.md/WEB.md).

Declarations: 6 top-level, 5 methods.

- `class SqlMigration` — `class SqlMigration {`
- `class SqlMigrationStatus` — `class SqlMigrationStatus {`
- `function sqli_migrations_valid` — `function sqli_migrations_valid( migrations:Vector<SqlMigration>):bool {`
- `function sql_consume_migration` — `function sql_consume_migration(item:SqlMigration):void {`
- `function sql_consume_status` — `function sql_consume_status(item:SqlMigrationStatus):void {`
- `class SqliApplied` — `class SqliApplied {`

## Methods

- `checksum_text():string`
- `clone():SqlMigration`
- `checksum():String`
- `clone():SqlMigrationStatus`
- `index_of(version:long long) :long long`
