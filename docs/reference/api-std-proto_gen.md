# `std/proto_gen.nx`

Import: `import "std/proto_gen.nx";` (or the `std:` form where documented in STDLIB.md/NUI.md/WEB.md).

Declarations: 10 top-level, 17 methods.

- `function g_is_scalar` — `function g_is_scalar(typ:string):bool {`
- `function g_scalar_nix` — `function g_scalar_nix(typ:string):string {`
- `function g_scalar_writer` — `function g_scalar_writer(typ:string):string {`
- `function g_scalar_wire` — `function g_scalar_wire(typ:string):long long {`
- `function g_scalar_packed_kind` — `function g_scalar_packed_kind(typ:string):string {`
- `function g_field_name` — `function g_field_name(name:string):string {`
- `function g_map_kind` — `function g_map_kind(key:string):long long {`
- `function g_short_name` — `function g_short_name(typ:string):string {`
- `function g_flat_name` — `function g_flat_name(typ:string):string {`
- `class GGeneratorBase` — `class GGeneratorBase {`

## Methods

- `line(text:string):void`
- `fail(message:string):bool`
- `resolve_kind(typ:string):long long`
- `resolve_nix(typ:string):string`
- `field_base_type(field:GField) :string`
- `field_type(field:GField):string`
- `is_packed(field:GField):bool`
- `generate_header():bool`
- `has_presence(field:GField):bool`
- `default_expr(field:GField):string`
- `gen_message_open(msg:GMessage):bool`
- `copy_field_lines(field:GField, src:string,dst:string):void`
- `gen_clone_assign(msg:GMessage):void`
- `gen_setters(msg:GMessage):void`
- `encode_one_lines(field:GField, expr:string,indent:string):void`
- `encode_repeated_lines(field:GField, expr:string):void`
- `gen_encode(msg:GMessage):void`
