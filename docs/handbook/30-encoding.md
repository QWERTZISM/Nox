# Encoding: JSON, gob, CSV, XML, multipart (0.94)

## The problem

Services speak encodings: JSON APIs, CSV imports, XML
feeds, multipart uploads, and — when both ends are Go —
gob. Before 0.94 Nox had Python-shaped `json`/`csv`/`xml`
subsets but no streaming decoder, no schema checks, no
gob wire format, and no Go-shaped CSV/XML/multipart
depth.

## Why this feature exists

`import "std:encoding";` gives the Go `encoding/*`
shapes: a chunk-fed `JsonDecoder` that yields values or
tokens as bytes arrive, a `JsonSchema` validator with
path-carrying errors, gob bytes that Go itself decodes,
and CSV/XML/multipart readers and writers with Go's
quoting, escaping and boundary rules.

## What breaks without it

Hand-rolled parsers accept what the other end rejects:
bare quotes in CSV, unknown JSON fields, mismatched XML
tags, multipart boundaries inside file bodies. Each
reader here validates the same way Go does and reports
the same class of error, so interop failures surface at
the boundary instead of downstream.

## Try it

```Nox
import "std/encoding.nx";
let user=json_object();
user.put(String.from("name"),json_string(String.from("ada")));
user.put(String.from("age"),json_int(36));
let encoder=JsonEncoder();
let _written=encoder.encode(user.clone());
let encoded=encoder.take_output();
print(encoded.to_string());
let person=gob_struct("Person");
person.field("Name",gob_string("ada"));
person.field("Age",gob_int(36));
let gob_result=gob_encode(person.clone());
let gob_data=gob_result.take();
print("gob bytes",gob_data.length());
let writer=CsvWriter();
let row=Vector<String>();
row.push(String.from("ada"));
row.push(String.from("36"));
writer.write(move row);
let csv_text=writer.flush();
print(csv_text.to_string());
```

```output
{"name":"ada","age":36}

gob bytes 48
ada,36

```

The gob bytes are real gob: Go's `gob.Decoder` reads
them into the matching struct (proven in
`tests/encoding.py` when a Go toolchain is present, with
golden vectors otherwise). Full contract and labelled
divergences: ENCODING.md in the tree root.

## Exercise

Feed a `JsonDecoder` one byte at a time and print each
value as it completes; then validate the values against
a `JsonSchema` with `additional_properties(false)` and
watch an unknown field get named. Finally encode the
same person as XML with `xml_marshal_indent`.

## Common mistake

Treating gob type ids as stable bytes. Go allocates them
from process history, so byte-compare only works for the
first composite type in a fresh process; the portable
proof is cross-decoding. The same caution applies to
map order: Nox sorts gob map keys, Go randomizes them,
and both decode identically.
