# `std/proto_gen_decode.nx`

Import: `import "std/proto_gen_decode.nx";` (or the `std:` form where documented in STDLIB.md/NUI.md/WEB.md).

Declarations: 1 top-level, 5 methods.

- `class GGeneratorDecode` — `class GGeneratorDecode extends GGeneratorBase {`

## Methods

- `decode_assign_lines(msg:GMessage, field:GField,expr:string, indent:string):void`
- `decode_value_lines(msg:GMessage, field:GField,indent:string):void`
- `decode_field_lines(msg:GMessage, field:GField):void`
- `decode_packed_lines(msg:GMessage, field:GField):void`
- `gen_decode(msg:GMessage):void`
