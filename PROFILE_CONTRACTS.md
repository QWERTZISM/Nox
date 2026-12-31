# Library profile contracts — Phase 3 (27 Dec 2026)

Contracts for the profile modules exercised by the Phase 3
applications (`projects/profile-cli`, `profile-service`,
`profile-data`) and depth suites. Catalog and support levels:
`PROFILE_CATALOG.md`. General rules for every module below:
must-use `Result` for fallible operations (ignoring one is a
compile error), checked arithmetic and bounds (trap = panic
exit 101, no unwinding), no implicit conversions, ownership: owned values
are move-only unless a `clone` is explicit, and `Send`/`Sync`
proof obligations apply before a value crosses threads.
Platform scope is Linux x86-64 executed; other targets are
labelled per module and are not claimed from Linux evidence.

## Core (order 1)

- `std/vector.nx`, `std/hashmap.nx`, `std/string_map.nx`,
  `std/string.nx`: owned containers. `push` amortized O(1),
  growth at least doubles capacity (allocation count is
  O(log n) for n pushes; `reserve` makes it exact). Indexing
  is bounds-checked; `get` returns `Option`, `at` traps out of
  range. `BorrowedView` is an index range re-validated against
  the live owner at every access: mutation through the owner
  is visible through the view, shrinking below the view range
  makes access trap, regrowing does not resurrect element
  identity (the range is what is validated), and
  `clone(view)`/`view_substring` produce owned copies that
  survive owner mutation. Move-only elements cannot be copied
  out through a view (compile error). Not thread-safe without
  external synchronization; sharing requires `Sync` proof.
- `std/arena.nx` (`TempArena`): checkpoint/rewind is LIFO;
  rewinding invalidates views created after the mark (access
  traps, never reads recycled bytes); `reset` invalidates all
  views; capacity is retained for reuse; `materialize(view)`
  returns an owned `String` that survives rewind/reset.
  Append amortized O(1). Single-threaded.
- `std/unicode.nx`, `std/unicode_bidi.nx`: Unicode 15.0.0 data
  (Indic_Conjunct_Break 15.1.0). Validation rejects overlong
  forms, surrogates, and values above U+10FFFF;
  `unicode_first_invalid` reports the byte offset. Persian
  text, ZWNJ (U+200C), and bidi reordering are executed in
  `tests/phase3_profiles.py`. Allocation: one owned `String`
  per transforming call. Pure functions; thread-safe.

## CLI (order 2)

- `std/fs.nx`, `std/io.nx`, `std/nx/os.nx`, `std/nx/pathlib.nx`,
  `std/nx/tempfile.nx`, `std/nx/argparse.nx`: paths are byte
  strings passed to the OS unchanged, so Unicode/Persian path
  names work where the filesystem does. Errors are
  `Result<_,int>` carrying errno-style codes; permission and
  missing-file failures are values, not panics. Atomic write
  pattern (profile-cli): write a temporary file in the target
  directory, then `rename_path` over the target; a failure or
  kill before the rename leaves the previous target intact.
  Same-file input/output must be rejected by the caller.
  Reads are bounded by an explicit caller limit
  (`read_text(path,limit)`); exceeding it is an error, not a
  truncation. Not internally synchronized.

## Services (order 3)

- `std/web/*`, `std/nx/socket.nx`, `std/nx/http_server.nx`,
  `std/nx/http_client.nx`, `std/async.nx`, `std/context.nx`,
  `std/sync.nx`: bounded worker/concurrency configuration is
  the backpressure mechanism; deadlines are caller-supplied
  timeouts on connect/read, expiry is a `Result` error.
  Graceful shutdown semantics are exactly what
  `projects/profile-service/README.md` records as executed;
  anything not executed there is not claimed. Sockets are
  owned; closing is explicit and idempotent behaviour is
  per-API. `Send`/`Sync` obligations are compile-checked
  (send_sync suite). TLS (`std/tls.nx`) is optional and
  separately selectable; live TLS/ACME evidence remains open
  (CLAUSE_MAP S6.17).

## Data (order 4)

- `std/nx/json.nx`, `std/nx/csv.nx`: parse errors are
  `Result` errors with no partial value; schema validation is
  the caller's layer (profile-data shows the pattern).
  Round-trip is byte-stable for values the serializer emits;
  independent-oracle checks use Python `json`/`csv`.
- `std/nx/zlib.nx`, `std/compress.nx`: compression is
  optional-backend selectable; decompression must use the
  capped form (`zlib_decompress_capped`) for untrusted input —
  exceeding the cap is an error, bounding memory.
- `std/sql.nx`: one pool surface over SQLite/PostgreSQL/MySQL;
  transactions roll back on error (executed against SQLite in
  profile-data; live PostgreSQL/MySQL labelled separately).
  Rows/args are owned; prepared statements are cloned
  explicitly. Pool is internally synchronized; a single
  connection is not shared across threads by the caller.

## Numeric (order 5, criteria depth only)

- `std/simd.nx`: fixed-width lane values, no allocation;
  checked forms trap on lane overflow, wrapping forms wrap —
  the choice is explicit in the name. Float lanes follow
  IEEE rules; NaN propagates. Scalar-vs-SIMD equivalence,
  including non-multiple tails handled by scalar remainder,
  is executed in `tests/phase3_profiles.py`.
- `std/blas.nx`: f64 level 1–3 over borrowed views; operands
  are not consumed; `gemv`/`gemm` compute into a temporary so
  output may alias input; summation is sequential (no
  reassociation), so results are reproducible and may differ
  in last ulps from reassociating BLAS.

## UI / C ABI (order 6, criteria depth only)

- `std/nui/*`: pure-Nox UI; headless rendering is
  deterministic; the X11 seam (`platform_x11.nx`) is the
  Linux native window/input path, linked only when imported
  (`-lX11`). DPI scaling, RTL/Persian text, and reference
  images are executed on Linux in Phase 3; native
  Windows/macOS loops are not run and not claimed.
- `std/cinterop.nx`: unsafe/FFI boundary stays explicit;
  see CINTEROP.md and SEMANTICS S7.
