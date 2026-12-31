# profile-data

One runnable Nox profile application: a bounded data pipeline
(Nox Bootstrap 0.122.0, local only).

It reads JSON records plus CSV rows, validates both against one
schema, aggregates `score` by `group`, stores every record in
SQLite (`:memory:`, via `std:sql`) with a deliberate
failing-batch rollback proof, and only then writes:

- `output.z` — the JSON summary payload, zlib-compressed
  (`std:nx/zlib`), round-tripped in-process with capped
  decompression (`zlib_decompress_capped`) before writing;
- `output.csv` — the same aggregation as CSV (`std:nx/csv`,
  CRLF row terminators, Python `csv` excel dialect).

JSON parsing/serialization is `std:nx/json`
(`json_loads_owned` / `json_dumps`, `PyJsonValue` kinds:
2 = int, 4 = string, 5 = array, 6 = object). Syntax is the
0.122 shape: `function` keyword, top-level statements, no
`main()`, must-use `Result` handled on every call.

## Schema

Both sources describe the same record:

| field   | type   | rule                                  |
|---------|--------|---------------------------------------|
| `id`    | int    | 1..1000000000, unique across sources  |
| `name`  | string | 1..128 printable ASCII bytes          |
| `group` | string | 1..128 printable ASCII bytes          |
| `score` | int    | 0..1000000                            |

- JSON: top-level array of objects with exactly those four
  fields. Types are strict — a `double` or `bool` where an int
  belongs, or a string `"10"` for `score`, is a schema error.
- CSV: header exactly `id,name,group,score`, then data rows of
  exactly 4 fields; `id`/`score` must be unsigned decimal
  (digits only, no sign or spaces). Quoted fields (embedded
  commas, doubled quotes) are supported by the parser and
  exercised in `fixtures/rows.csv`.

## Bounded memory (explicit caps, enforced before use)

| cap                  | value  | meaning                                            |
|----------------------|--------|----------------------------------------------------|
| `MAX_INPUT_BYTES`    | 16384  | per input file; read into a cap+1 buffer, so one extra byte proves oversize without loading the whole file |
| `MAX_RECORDS_SOURCE` | 512    | JSON records and CSV data rows, each               |
| `MAX_FIELD_BYTES`    | 128    | `name` / `group` length in bytes                   |
| `MAX_GROUPS`         | 128    | distinct groups; bounds payload and CSV output size |
| `MAX_DECOMPRESSED`   | 65536  | cap passed to `zlib_decompress_capped` (zip-bomb guard); a cap one byte below the payload size is also proven rejected (err 2) on every successful run |

Worst-case total score is 1024 × 1000000, far inside i64;
arithmetic is checked regardless.

## Build and run (verified 27 Dec 2026)

Build from this directory with the project wrapper, which
stages `std/` and invokes the `nxc-self` driver at the work
root (`../../nxc-self`). A direct `../../nxc-self check
main.nx` does **not** work from here — verified: it fails with
`std/nx/json.nx:1:1: error: unreadable module or exceeds
4 MiB combined source`, because `std:` imports resolve
relative to the entry file's directory. That is why
`nix.toml` / `nix.lock` are part of the deliverable, matching
the other `projects/*` apps.

```sh
cd ~/workspace/nix-mission-20261227/work/projects/profile-data
../../nx build
./build/profile-data fixtures/records.json fixtures/rows.csv out.z out.csv
echo exit=$?
```

Verified output (stdout, exit 0; `out.z` 104 bytes,
`out.csv` 54 bytes):

```text
status=ok
json_records=3
csv_records=3
records=6
groups=3
total_score=38
payload_bytes=180
compressed_bytes=104
roundtrip=json+csv+zlib ok
capped_decompress_rejected=true
db_rows=6
db_rows_after_rollback=6
rollback_duplicate_error=19
output_z=out.z
output_csv=out.csv
exit=0
```

`db_rows_after_rollback=6` is the rollback proof: after
committing all 6 records, a second transaction inserts a valid
sentinel row and then a duplicate primary key; the duplicate
is rejected (SQLite error 19, constraint violation), the
transaction is rolled back, and `SELECT COUNT(*)` still
returns 6 — the sentinel did not survive either.

Decompressed payload (180 bytes, trailing newline):

```json
{"records": 6, "total_score": 38, "groups": [{"group": "alpha", "count": 3, "total": 17}, {"group": "beta", "count": 2, "total": 10}, {"group": "gamma", "count": 1, "total": 11}]}
```

`out.csv` (CRLF line endings):

```csv
group,count,total
alpha,3,17
beta,2,10
gamma,1,11
```

## Failure cases (verified)

Every failure prints one line to stderr, exits nonzero, and
writes **no partial output**: outputs are opened only after
all validation, round-trips, and the database proof succeed.
Verified by deleting `out.z`/`out.csv` before each run and
confirming both are still absent afterwards; a pre-existing
output file is left byte-for-byte untouched on failure
(verified with sentinel contents).

| case | command (after `../../nx build`) | stderr | exit |
|------|----------------------------------|--------|------|
| malformed JSON | `./build/profile-data fixtures/malformed.json fixtures/rows.csv out.z out.csv` | `error: malformed JSON at byte 25` | 4 |
| malformed CSV (unterminated quote) | `./build/profile-data fixtures/records.json fixtures/malformed.csv out.z out.csv` | `error: malformed CSV (code 1)` | 5 |
| oversize input (17054-byte fixture, cap 16384) | `./build/profile-data fixtures/oversize.json fixtures/rows.csv out.z out.csv` | `error: oversize JSON input (cap 16384 bytes)` | 3 |
| schema error (`score` is a string) | `./build/profile-data fixtures/schema.json fixtures/rows.csv out.z out.csv` | `error: schema: JSON field type mismatch (id/score int, name/group string)` | 6 |
| usage | `./build/profile-data` | `usage: profile-data <records.json> <rows.csv> <output.z> <output.csv>` | 2 |

Also verified (ad-hoc, not a fixture): a CSV row reusing a
JSON `id` gives `error: schema: duplicate id across JSON/CSV
records`, exit 6, no outputs.

Exit codes: 0 ok, 2 usage, 3 oversize input, 4 malformed
JSON, 5 malformed CSV, 6 schema error, 7 I/O or internal.

## Independent oracle (python3 stdlib, verified)

Run after the success command above. It recomputes the
aggregation from the fixtures with Python's `json`/`csv`,
decompresses `out.z` with `zlib`, and asserts both outputs
match exactly; it also shows capped decompression truncating
at the cap with unconsumed input remaining.

```sh
python3 - <<'PY'
import zlib, json, csv, io
raw = open('out.z', 'rb').read()
payload = zlib.decompress(raw)
doc = json.loads(payload)
rows = list(csv.reader(io.StringIO(open('out.csv', newline='').read())))
recs = json.load(open('fixtures/records.json'))
with open('fixtures/rows.csv', newline='') as f:
    for r in csv.DictReader(f):
        recs.append({'id': int(r['id']), 'name': r['name'],
                     'group': r['group'], 'score': int(r['score'])})
groups = {}
for r in recs:
    g = groups.setdefault(r['group'],
                          {'group': r['group'], 'count': 0, 'total': 0})
    g['count'] += 1
    g['total'] += r['score']
expected = {'records': len(recs),
            'total_score': sum(r['score'] for r in recs),
            'groups': [groups[k] for k in sorted(groups)]}
assert doc == expected, 'JSON payload mismatch'
assert rows == [['group', 'count', 'total']] + [
    [g['group'], str(g['count']), str(g['total'])]
    for g in expected['groups']]
d = zlib.decompressobj()
out = d.decompress(raw, len(payload) - 1)
print('payload', payload.decode(), end='')
print('expected', expected)
print('capped_oracle truncated_to', len(out),
      'unconsumed', len(d.unconsumed_tail))
print('ORACLE OK')
PY
```

Verified oracle output:

```text
payload {"records": 6, "total_score": 38, "groups": [{"group": "alpha", "count": 3, "total": 17}, {"group": "beta", "count": 2, "total": 10}, {"group": "gamma", "count": 1, "total": 11}]}
expected {'records': 6, 'total_score': 38, 'groups': [{'group': 'alpha', 'count': 3, 'total': 17}, {'group': 'beta', 'count': 2, 'total': 10}, {'group': 'gamma', 'count': 1, 'total': 11}]}
capped_oracle truncated_to 179 unconsumed 5
ORACLE OK
```

## Files

- `main.nx` — the whole application (581 lines).
- `fixtures/records.json`, `fixtures/rows.csv` — success inputs.
- `fixtures/malformed.json`, `fixtures/malformed.csv`,
  `fixtures/oversize.json` (17054 bytes),
  `fixtures/schema.json` — one fixture per failure case.
- `nix.toml`, `nix.lock` — project manifest for `../../nx build`.
- `build/profile-data` — built binary (regenerated by the
  build command; `out.z` / `out.csv` are the verified
  success-run outputs).

## Honest gaps

- SQLite is `:memory:` only, as specified; nothing is
  persisted, and no PostgreSQL/MySQL path is exercised.
- `name`/`group` are printable-ASCII only by schema design
  (the JSON parser itself is strict UTF-8); non-ASCII names
  are a schema error here, not a parser limit.
- If the second output write itself fails (e.g. disk full
  between the two writes), the first output remains; the
  no-partial-output guarantee covers every validation,
  parse, oversize, schema, round-trip, and database failure,
  which all happen before either file is opened.
- Caps are deliberately small profile limits, not tuned
  production values; raising them is a constant change plus
  re-verification.
