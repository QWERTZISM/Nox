# profile-cli — atomic UTF-8 file transform (Nox 0.122.0)

Reads a text file, validates it as strict UTF-8, transforms it, and
writes the result **atomically**: the output path is never opened for
writing. Instead a uniquely named temp file is created in the output's
own directory, streamed into, fsynced, closed, and then renamed over
the output. If anything fails — or the process is killed before the
rename — a pre-existing output file is byte-for-byte untouched.

```
profile-cli <input> <output> [upper|number|copy]
  upper   (default) ASCII a-z -> A-Z; every other byte kept as-is
          (Persian / non-ASCII UTF-8 sequences pass through unchanged)
  number  prefix each line with "N: " (a final line without a
          trailing newline is numbered; no extra line is invented
          after a trailing newline; empty file stays empty)
  copy    validate UTF-8 and copy unchanged
```

Exit codes: `0` ok · `2` usage / unknown transform / input == output ·
`3` input open/read error · `4` invalid UTF-8 · `5` output
temp/write/sync/rename error. Errors go to stderr; one summary line
goes to stdout on success.

## Build and run (verified literally from the work root)

`std:` imports resolve against the entry file's directory, so a project
under `projects/` is built with the project tool `nx`, which stages
`std/` next to `main.nx` and drives `./nxc-self` (direct
`./nxc-self build projects/profile-cli/main.nx ...` fails looking for
`projects/profile-cli/std/stream.nx` — verified). From the work root:

```sh
(cd projects/profile-cli && ../../nx build)
# <tree>/projects/profile-cli/build/profile-cli   (exit 0)

./projects/profile-cli/build/profile-cli projects/profile-cli/fixtures/sample.txt projects/profile-cli/out-upper.txt upper
# ok transform=upper bytes_in=80 bytes_out=80 lines=4 output=projects/profile-cli/out-upper.txt   (exit 0)
cmp projects/profile-cli/out-upper.txt projects/profile-cli/fixtures/expected-upper.txt && echo CMP_UPPER_OK
cat projects/profile-cli/out-upper.txt
# HELLO PROFILE
# سلام دنیا
# MIXED CASE 123!
# آخرین خط بدون NEWLINE        (no trailing newline, as in the fixture)

./projects/profile-cli/build/profile-cli projects/profile-cli/fixtures/sample.txt projects/profile-cli/out-number.txt number
# ok transform=number bytes_in=80 bytes_out=92 lines=4 output=projects/profile-cli/out-number.txt   (exit 0)
cmp projects/profile-cli/out-number.txt projects/profile-cli/fixtures/expected-number.txt && echo CMP_NUMBER_OK
# 1: hello profile
# 2: سلام دنیا
# 3: Mixed Case 123!
# 4: آخرین خط بدون newline
```

`fixtures/sample.txt` (80 bytes, 4 lines, last line unterminated) mixes
ASCII and Persian; `fixtures/expected-upper.txt` /
`fixtures/expected-number.txt` are the exact expected outputs;
`fixtures/invalid.bin` is `good line\nbad \xff\xfe bytes\n`.

## How it works / APIs used (signatures inspected before use)

- `std/stream.nx` — `stream_open_reader_buffered(path,65536)` /
  `FileReader.read_chunk():Result<String,int>` and
  `stream_open_writer_buffered(path,65536)` /
  `FileWriter.write(String)`, `.sync()` (flush + fsync), `.close()`.
  This is the chunked API, so memory is bounded by a few 64 KiB
  chunks **independent of file size — there is no size cap** on this
  path (unlike `std/fs.nx read_text` / `std/nx/io.nx
  io_open_read_bytes`, which cap whole-file reads at 64 MiB, and
  `read_text` also rejects NUL bytes; neither is used).
- Strict UTF-8 validation is an incremental state machine in
  `main.nx` fed byte-by-byte across chunk boundaries: it rejects
  stray continuations, overlong forms, UTF-16 surrogates, code
  points above U+10FFFF, and truncated sequences, reporting the
  byte offset of the first invalid sequence. Each chunk is fully
  validated before any of it is written to the temp file.
- `std/nx/tempfile.nx` — `tempfile_mkstemp(".profile-cli-",".tmp",dir)`
  creates the temp file O_EXCL with mode 0600 in the output's
  directory (same filesystem ⇒ atomic rename). Consequently the
  finished output always has mode **0600**, whatever a previous
  output's mode was.
- `std/nx/pathlib.nx` — `pathlib_path(output).parent()` for the temp
  directory (`.` for a bare filename, `/` for `/file`).
- `std/nx/os.nx` — `os_path_abspath` (normalized absolute path;
  `input`, `./input`, `dir/../input` all collide for the
  input == output rejection), `os_path_isdir`, `os_rename`,
  `os_remove` (temp cleanup on handled errors).
- `std/nx/sys.nx` — `sys_stdout_write` / `sys_stderr_write`;
  arguments via `argc()` / `arg(i)`, exit via `set_exit_code()`.
  `std/nx/argparse.nx` was inspected but not used: three positional
  arguments with exact custom exit codes are clearer hand-rolled.
- All `Result` values are consumed (must-use); partial writes
  (`written != chunk length`) are treated as errors.

Interruption safety: before the rename, the output still names the
old inode and the new content exists only in
`.profile-cli-XXXXXX.tmp` in the same directory. A hard kill leaves
that orphan temp file behind (delete it manually); handled errors
remove it. Readers see either the complete old or complete new
output, never a partial one. Caveat: file contents are fsynced
before rename, but the directory entry is not fsynced after rename
(no dir-fsync API in the stdlib), so power-loss durability of the
rename itself is filesystem-dependent.

Cross-platform notes: paths are legacy NUL-terminated strings at the
stdlib boundary; non-ASCII (Persian) path bytes pass through
unchanged (verified below). Line handling is `\n`-based; `\r` is an
ordinary byte and is preserved. Symlink/hardlink aliases of
input == output are not detected (`PyStat` exposes no inode);
rename replaces the output directory entry, so an aliased input's
contents still survive — only the literal same-path case is rejected.

## Verified test results (27 Dec 2026, this tree, exit codes exact)

Success cases:

| Case | Result |
|---|---|
| `upper` / `number` / `copy` on `fixtures/sample.txt` | exit 0; summaries `bytes_in=80 bytes_out=80 lines=4` (upper/copy), `bytes_out=92` (number); copy `cmp`-identical to input; Persian bytes preserved |
| Persian directory + file names (`پوشه-فارسی/ورودی.txt` → `خروجی.txt`, upper) | exit 0, correct transformed content |
| 73,400,334-byte file (70 MiB, above the 64 MiB whole-file cap), upper | exit 0 in ~1.0 s, `lines=1497966`, output same size, head verified `HELLO WORLD...` |
| 2-byte Persian char split across the 64 KiB chunk boundary (offset 65535) | exit 0, bytes preserved (`A\xd8\xb3B\n` at the boundary) |
| Empty file, `number` | exit 0, `bytes_in=0 bytes_out=0 lines=0`, empty output |

Failure cases (pre-existing output verified unchanged in every case,
and no temp file left behind except where noted):

| Case | stderr (exact) | Exit |
|---|---|---|
| Invalid UTF-8 (`fixtures/invalid.bin`) over existing output | `error: invalid UTF-8 in input '.../invalid.bin' at byte offset 14; output untouched` | 4 |
| Truncated UTF-8 (`abc\xd8`) | `error: truncated UTF-8 sequence in input '...' at byte offset 3; output untouched` | 4 |
| Overlong (`\xc0\xaf`), surrogate (`\xed\xa0\x80`) | `error: invalid UTF-8 ... at byte offset 0; output untouched` | 4 |
| Input == output (`sample.txt` vs `./sample.txt`) | `error: input and output are the same file: ...` | 2 |
| No args / unknown transform `bogus` | usage text (unknown transform also prints `error: unknown transform 'bogus' (expected upper\|number\|copy)` first) | 2 |
| Missing input | `error: cannot open input '...' (errno 2)` | 3 |
| Input is a directory / output is a directory | `error: input is a directory: ...` / `error: output is a directory: ...` | 3 / 5 |
| Output in nonexistent directory | `error: cannot create temp file in output directory '...' (errno 2); output untouched` | 5 |
| Permission-denied output dir (run as `nobody`, dir mode 555) | `error: cannot create temp file in output directory '/tmp/pc-perm/ro' (errno 13); output untouched` | 5 |
| Partial write (`ulimit -f 64`, SIGXFSZ ignored, 70 MiB input) | `error: write to temp file failed (errno 27); output untouched`, temp removed | 5 |
| Killed with `kill -9` mid-stream (FIFO input, partial data) | process exit 137; pre-existing output still `ORIGINAL-BEFORE-KILL`; orphan `.profile-cli-aEKsJb.tmp` left in output dir (expected; removed manually in the test) | — |

## Files

- `main.nx` — the whole application (validator + CLI).
- `nix.toml`, `nix.lock` — project manifest/lock (`nx build`).
- `fixtures/sample.txt`, `fixtures/expected-upper.txt`,
  `fixtures/expected-number.txt`, `fixtures/invalid.bin`.
- `build/profile-cli` — built binary (105,304 bytes) plus the `nx`
  cache stamp; rebuild with the command above.

## Known gaps

- No directory fsync after rename (no stdlib API) — see caveat above.
- Output mode is always 0600 (mkstemp); previous output permissions
  and ownership are not preserved (no chmod/preserve step).
- Symlink/hardlink input==output aliases are not detected (no inode
  in `PyStat`); content still survives via rename semantics.
- A hard kill leaves an orphan `.profile-cli-*.tmp`; there is no
  stale-temp reaper.
- Only `\n` line semantics; no CRLF translation (by design, bytes are
  preserved), no BOM handling (a BOM is valid UTF-8 and passes
  through; under `number` it stays after the `1: ` prefix).
