# Encoding — Go parity (0.94)

`import "std:encoding";` (or `std/encoding.nx`) brings in
the Go `encoding/*` depth tranche. Individual modules may
be imported directly. Values are explicit trees
(`PyJsonValue`, `GobValue`, `PyXmlElement`); there is no
reflection or struct-tag marshaling anywhere in this
tranche — that divergence is labelled in each module
header and below.

## JSON (`std/encoding_json.nx`)

- `json_marshal` / `json_marshal_noescape` /
  `json_marshal_indent`: Go shapes — compact separators,
  HTML escaping on by default (`<`, `>`, `&` become
  `\u003c` etc.), U+2028/U+2029 always escaped, invalid
  UTF-8 replaced with U+FFFD, NaN/Inf rejected
  (err 3001), Go float formatting (`2.0` → `2`,
  fixed notation for 1e-6 ≤ |v| < 1e21).
- `JsonEncoder`: streaming, `set_escape_html`,
  `set_indent(prefix, indent)`, `encode` appends the
  value plus `\n`; `take_output` drains the buffer.
- `JsonDecoder`: chunk-fed (`feed`/`feed_text`/`finish`),
  `decode` returns one value per call (`none` = need more
  input), `token` walks delimiters/strings/numbers/
  bools/null with syntax-state validation, `more()`,
  `input_offset()`, `use_number_on()` keeps number
  literals. Parse errors are byte offset+1.
- `json_valid`, `json_compact`, `json_indent` on raw text,
  preserving number literals byte for byte.
- Parsing is strict UTF-8 (0.122, inherited from
  `std/nx/json.nx`): invalid UTF-8 in strings/keys,
  lone/invalid `\u` surrogates and unescaped control
  characters are parse errors, where Go substitutes
  U+FFFD (labelled divergence). Marshal-side invalid
  UTF-8 still becomes U+FFFD like Go.
- `JsonSchema` validation (schema-ish subset):
  type/required/properties/items/enum/minimum/maximum/
  minLength/maxLength/minItems/maxItems/
  additionalProperties/format (email/uuid/date-time
  shallow shape checks). Errors carry paths
  (`$.age: below minimum`). `json_decode_schema` parses
  and validates in one step; `json_unknown_fields` is the
  DisallowUnknownFields shape. No regex `pattern` keyword.

## Gob + binary (`std/encoding_gob.nx`,
`std/encoding_gob_decode.nx`)

Wire-compatible gob subset: bool/int/uint64/float64/
string/[]byte, slices, maps, named structs of those,
nested. Real gob framing: length-prefixed messages, type
descriptions, delta-encoded struct fields, zero fields
omitted, gob varints, byte-reversed float bits, the zero
byte after the type id for non-struct top-level values.
`GobEncoder` reuses type descriptions across encodes;
`GobDecoder` is chunk-fed. Bytes produced here decode
with Go's `gob.Decoder` and vice versa for this subset
(golden vectors + live Go cross-check in
`tests/encoding.py`).

Labelled divergences: no pointers/interfaces/complex/
channels/functions, no custom GobEncoder/BinaryMarshaler/
TextMarshaler types, map keys are built from text (int/
uint/bool keys decode to their text form), map encoding
order is sorted by key (Go randomizes; output decodes
identically), empty slice/map struct fields are omitted
like nil ones, struct identity is name+field list (no
package path), and type-id allocation is sequential from
64 (Go's allocation is process-history dependent, so
byte-identity holds for first-composite-in-fresh-process
cases and cross-decoding is the general proof).
Errors: 3101 invalid, 3102 unsupported, 3103 truncated.

`encoding/binary`: `BinaryOrder` big/little endian
put/get for u16/u32/u64/i16/i32/i64/f32/f64,
`binary_put_uvarint`/`binary_put_varint` (LEB128, not
gob varints) with overflow errors, `binary_size` over
the struct format subset.

## CSV / XML / multipart (`std/encoding_text.nx`,
`std/encoding_multipart.nx`)

- `CsvReader`: Comma, Comment, FieldsPerRecord
  (0 = infer from first record, -1 = any), LazyQuotes,
  TrimLeadingSpace, line/error_line tracking; blank and
  comment lines skipped, `\r\n` inside quoted fields
  normalized to `\n`. Errors 3201 bare quote, 3202 quote
  after closing quote, 3203 field count, 3204
  unterminated. `CsvWriter`: Comma, UseCRLF, Go quoting
  rules (including `\.` and leading-space fields).
  No ReuseRecord (records are fresh values).
- XML: `xml_marshal` / `xml_marshal_indent` over
  `PyXmlElement` with Go escaping (`&#34;`, `&#x9;`, …)
  and `<a></a>` empty elements; `XmlEncoder` streaming
  elements/tokens; `XmlDecoder` chunk-fed token stream
  (start/end/chardata/comment/procinst/directive),
  Strict mode (mismatched end tag err 3404, unknown
  entity err 3402), entity map, non-strict auto-close,
  `skip()`. No namespace URL resolution (names literal).
- Multipart: `MultipartWriter` with boundary validation
  (Go rules, ≤70 chars), sorted part headers,
  `create_form_file`/`write_field`/`create_part`,
  `form_data_content_type()`; `MultipartReader` chunk-fed
  `read_part`/`read_form`, preamble/epilogue ignored,
  delimiter only at line start, `multipart_parse_boundary`.
  Parts are buffered whole; boundary randomness is
  caller-supplied (deterministic by design).

## ASCII encodings (`std/encoding_ascii.nx`)

`Base64Encoding` objects (std/url/raw-std/raw-url,
`with_padding`, `strict_on` rejects non-zero trailing
bits), `encoded_len`, corrupt-input errors as offset+1;
`hex_encode`/`hex_decode` (Go error offsets, odd length
err = length) and `hex_dump` (Go layout);
`base32_encode`/`base32_decode` std + hex alphabets with
or without padding; `ascii85_encode`/`ascii85_decode`
(no `<~ ~>` delimiters, `z` zero group);
`qp_encode`/`qp_decode` quoted-printable with 75-column
soft breaks.

## Proof

`tests/encoding.py`: golden vectors produced by Go 1.22
(fresh process per gob value) and Python 3.12 stdlib,
plus live cross-checks when a Go toolchain is obtainable
(Go re-encodes the golden struct and decodes the bytes
this build produces, including a nested struct); absent
Go prints SKIP and is not counted. Python checks always
run.
