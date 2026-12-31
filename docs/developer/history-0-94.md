# 0.94 — encoding (Go parity)

Why: 0.91–0.93 closed net/http, context/concurrency and
database/sql; the next Go backend pillar is `encoding/*`
depth — streaming JSON with validation, gob/binary wire
formats, and CSV/XML/multipart at Go fidelity, instead of
only the Python-shaped tier-1 subsets.

How: `std/encoding_json.nx` (Go marshal shapes over
`PyJsonValue`, chunk-fed `JsonEncoder`/`JsonDecoder` with
token stream and input offset, raw-text
Valid/Compact/Indent preserving number literals,
`JsonSchema` validator stored as canonical JSON text),
`std/encoding_gob.nx` + `std/encoding_gob_decode.nx`
(`GobValue` tree with internal repr children, real gob
framing/type descriptions/delta fields/zero omission,
`BinaryOrder` + LEB128 varints), `std/encoding_text.nx`
(CSV reader/writer with Go quoting and error classes,
XML marshal/indent + token decoder with strict/entity/
auto-close modes), `std/encoding_multipart.nx` (writer
with boundary validation and sorted headers, chunk-fed
reader), `std/encoding_ascii.nx` (base64 Encoding
objects with strict mode, hex offsets/dump, base32,
ascii85, quoted-printable), facade `std/encoding.nx`.

Two wire details were caught only by comparing against
Go byte for byte: predefined gob type ids are
bool=1..string=6 with the first user type at 64 (not
65), and non-struct top-level values carry a zero byte
after the type id. Map/slice type descriptions carry a
name only when the type is reached through a struct
field. Go's id allocation beyond that is process-history
dependent, so byte-identity is claimed for
first-composite-in-fresh-process cases and cross-decoding
is the general proof.

Proof: `tests/encoding.py` golden vectors from Go 1.22
(fresh process per gob value) and Python 3.12, plus live
Go cross-checks when obtainable (Go decodes Nox-produced
struct/slice/map/nested-struct bytes; absent Go is a
printed SKIP, not counted). Handbook ch30, ENCODING.md,
reference regenerated. The deprecated `std:py/` alias is
extended one release and removed after 0.94. Not
stable/1.0.
