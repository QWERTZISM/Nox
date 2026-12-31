# `std/encoding_json.nx`

Import: `import "std/encoding_json.nx";` (or the `std:` form where documented in STDLIB.md/NUI.md/WEB.md).

Declarations: 22 top-level, 32 methods.

- `function enc_json_double_text` — `function enc_json_double_text(v:double):String {`
- `function json_escape_string` — `function json_escape_string(text:String,escape_html:bool):String {`
- `function enc_json_marshal_inner` — `function enc_json_marshal_inner(value:PyJsonValue,escape_html:bool, prefix:string,indent:string, level:long long):Result<String,int> {`
- `function json_marshal` — `function json_marshal(value:PyJsonValue):Result<String,int> {`
- `function json_marshal_noescape` — `function json_marshal_noescape(value:PyJsonValue):Result<String,int> {`
- `function json_marshal_indent` — `function json_marshal_indent(value:PyJsonValue,prefix:string, indent:string):Result<String,int> {`
- `function json_valid` — `function json_valid(text:string):bool {`
- `function json_valid_owned` — `function json_valid_owned(text:String):bool {`
- `function enc_json_raw` — `function enc_json_raw(text:String,prefix:string, indent:string):Result<String,long long> {`
- `function json_compact` — `function json_compact(text:string):Result<String,long long> {`
- `function json_indent` — `function json_indent(text:string,prefix:string, indent:string):Result<String,long long> {`
- `class JsonEncoder` — `class JsonEncoder {`
- `class JsonToken` — `class JsonToken {`
- `class JsonDecoder` — `class JsonDecoder {`
- `class JsonSchema` — `class JsonSchema {`
- `function enc_json_type_name` — `function enc_json_type_name(value:PyJsonValue):string {`
- `function enc_json_codepoints` — `function enc_json_codepoints(text:String):long long {`
- `function enc_json_format_ok` — `function enc_json_format_ok(name:string,text:String):bool {`
- `function enc_json_validate_container` — `function enc_json_validate_container(schema:PyJsonValue, value:PyJsonValue,path:string):Vector<String> {`
- `function enc_json_validate_list` — `function enc_json_validate_list(schema:PyJsonValue, value:PyJsonValue, path:string):Vector<String> {`
- `function json_unknown_fields` — `function json_unknown_fields(value:PyJsonValue, allowed:Vector<String>) :Vector<String> {`
- `function json_decode_schema` — `function json_decode_schema(text:string,schema:JsonSchema) :Result<PyJsonValue,Vector<String>> {`

## Methods

- `set_escape_html(on:bool):void`
- `set_indent(prefix:string,indent:string):void`
- `encode(value:PyJsonValue):Result<long long,int>`
- `buffered():long long`
- `take_output():String`
- `as_string():String`
- `set_text(value:String):void`
- `feed(chunk:String):void`
- `feed_text(chunk:string):void`
- `finish():void`
- `use_number_on():void`
- `input_offset():long long`
- `buffered():String`
- `more():bool`
- `decode():Result<Option<PyJsonValue>,long long>`
- `token():Result<Option<JsonToken>,long long>`
- `of_type(kind:string):JsonSchema`
- `from_json(text:string) :Result<JsonSchema,long long>`
- `to_json():String`
- `require(name:string):void`
- `property(name:string,sub:JsonSchema):void`
- `items(sub:JsonSchema):void`
- `enum_value(value:PyJsonValue):void`
- `minimum(value:double):void`
- `maximum(value:double):void`
- `min_length(value:long long):void`
- `max_length(value:long long):void`
- `min_items(value:long long):void`
- `max_items(value:long long):void`
- `additional_properties(allowed:bool):void`
- `format(name:string):void`
- `validate(value:PyJsonValue):Vector<String>`
