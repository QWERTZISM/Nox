# nx-proto — .proto → Nox codec generator (item 13 tranche D)

Standalone pure-Nox generator (bproto depth). Adds what
`tools/proto_codegen.py` rejects: `map` fields with
deterministic key-sorted encoding (`PdMap`), `oneof` with
last-one-wins decode, case tracking and `set_<field>`
setters, reserved range/name validation, and duplicate
field number/name detection. Generated services validate
call metadata via `std/grpc_depth.nx`.

```sh
(cd projects/nx-proto && ../../nx build)
./projects/nx-proto/build/nx-proto input.proto -o output.nx
./projects/nx-proto/build/nx-proto --check input.proto
```

Subset: proto3 (proto2 labels accepted), package, nested
messages, enums, oneof, `map<K,V>` with K in
string/bool/int32/int64/uint32/uint64, repeated/optional/
required, reserved, service/rpc with streaming. Imports are
accepted but types must be defined in the same file. Field
options other than `[packed=true/false]` are ignored
(labelled in generated code). Groups, extensions and
well-known-type imports are clear errors, never silently
dropped. Map values use `PdMap` raw accessors
(`put_s_varint`, `get_s_len`, ...); sint values need
`pb_zigzag32/64`, message values decode from the entry
payload with `Msg.decode`. Exit 0 ok, 1 parse/generate/IO
error, 2 usage. Layout: `main.nx` (CLI, single-file app pattern) over
`std/proto_gen_schema.nx` (tokenizer/parser) and
`std/proto_gen.nx` + `std/proto_gen_decode.nx` +
`std/proto_gen_service.nx` (codegen).
