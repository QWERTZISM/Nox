# `std/proto_gen_schema.nx`

Import: `import "std/proto_gen_schema.nx";` (or the `std:` form where documented in STDLIB.md/NUI.md/WEB.md).

Declarations: 13 top-level, 26 methods.

- `class GField` — `class GField {`
- `class GMessage` — `class GMessage {`
- `class GEnum` — `class GEnum {`
- `class GRpc` — `class GRpc {`
- `class GService` — `class GService {`
- `class GSchema` — `class GSchema {`
- `class GTokenStream` — `class GTokenStream {`
- `function g_is_ident_start` — `function g_is_ident_start(b:unsigned char):bool {`
- `function g_is_ident_char` — `function g_is_ident_char(b:unsigned char):bool {`
- `function g_tokenize` — `function g_tokenize(text:String):GTokenStream {`
- `function g_unquote` — `function g_unquote(token:string):string {`
- `function g_parse_int` — `function g_parse_int(text:string):long long {`
- `class GParser` — `class GParser {`

## Methods

- `clone():GField`
- `clone():GMessage`
- `clone():GEnum`
- `clone():GRpc`
- `clone():GService`
- `field_count():long long`
- `peek():string`
- `next():string`
- `fail(message:string):bool`
- `expect(token:string):bool`
- `skip_to_semicolon():bool`
- `skip_block():bool`
- `parse():bool`
- `parse_enum(prefix:string):bool`
- `skip_options():bool`
- `parse_message(prefix:string):bool`
- `take_last_oneof_fields() :Vector<GField>`
- `take_reserved():Vector<long long>`
- `take_reserved_names() :Vector<string>`
- `parse_oneof():bool`
- `parse_reserved():bool`
- `parse_field(oneof_name:string) :Option<GField>`
- `parse_service():bool`
- `take_schema():GSchema`
- `validate_schema():bool`
- `validate_message(msg:GMessage) :bool`
