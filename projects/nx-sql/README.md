# nx-sql — sqlite3-CLI-subset shell (item 13 tranche D)

Dogfoods `std/nx/sqlite3.nx` over the libsqlite3 host seam.

```sh
(cd projects/nx-sql && ../../nx build)
./projects/nx-sql/build/nx-sql [-csv|-list] [-header|-noheader]
    [-batch] [DB] [SQL...]
```

DB defaults to `:memory:`. SQL arguments run in order (leading
`.` = dot command); otherwise stdin is read line by line, SQL
accumulating until `;` (CREATE TRIGGER until `END;`), a pending
statement at EOF still runs, and no prompt is printed (batch
behaviour; `-batch` accepted as a no-op). Dot commands:
`.tables [PATTERN]`, `.schema [PATTERN]`, `.mode [list|csv]`,
`.headers on|off`, `.separator TEXT`, `.nullvalue TEXT`,
`.help`, `.quit`/`.exit`. List mode joins with `|`, csv mode
quotes per RFC 4180, NULL is empty, reals are formatted by
SQLite's own `printf('%!.15g',?)` (byte-identical to the CLI),
blobs are raw unless they contain NUL (then `X'..'` hex,
labelled). `.tables` wraps at 80 columns instead of the CLI's
column alignment. Errors are CLI-shaped, processing continues,
exit 1 if anything failed, 2 for usage errors.
