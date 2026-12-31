# `std/proto_wkt.nx`

Import: `import "std/proto_wkt.nx";` (or the `std:` form where documented in STDLIB.md/NUI.md/WEB.md).

Declarations: 35 top-level, 17 methods.

- `function pdi_without_field` — `function pdi_without_field(fields:Vector<PbField>, number:long long):Vector<PbField> {`
- `function pd_merge` — `function pd_merge(base:String,overlay:String, singular:Vector<long long>, message_fields:Vector<long long>) :Result<String,int> {`
- `class PdTimestamp` — `class PdTimestamp {`
- `class PdDuration` — `class PdDuration {`
- `function pd_any_type_url_valid` — `function pd_any_type_url_valid(url:String):bool {`
- `class PdAny` — `class PdAny {`
- `function pd_wrap_varint` — `function pd_wrap_varint(value:unsigned long long) :String {`
- `function pd_wrap_int64` — `function pd_wrap_int64(value:long long):String {`
- `function pd_wrap_int32` — `function pd_wrap_int32(value:long long):String {`
- `function pd_wrap_bool` — `function pd_wrap_bool(value:bool):String {`
- `function pd_wrap_string` — `function pd_wrap_string(value:String):String {`
- `function pd_wrap_bytes` — `function pd_wrap_bytes(value:String):String {`
- `function pd_wrap_double` — `function pd_wrap_double(value:double):String {`
- `function pd_wrap_float` — `function pd_wrap_float(value:double):String {`
- `function pdi_unwrap_field` — `function pdi_unwrap_field(data:String) :Result<Option<PbField>,int> {`
- `function pd_unwrap_varint` — `function pd_unwrap_varint(data:String) :Result<Option<unsigned long long>,int> {`
- `function pd_unwrap_int64` — `function pd_unwrap_int64(data:String) :Result<Option<long long>,int> {`
- `function pd_unwrap_string` — `function pd_unwrap_string(data:String) :Result<Option<String>,int> {`
- `function pd_unwrap_bytes` — `function pd_unwrap_bytes(data:String) :Result<Option<String>,int> {`
- `function pd_unwrap_double` — `function pd_unwrap_double(data:String) :Result<Option<double>,int> {`
- `function pd_empty_valid` — `function pd_empty_valid(data:String) :Result<long long,int> {`
- `function pd_field_mask_path_valid` — `function pd_field_mask_path_valid(path:string):bool {`
- `function pd_field_mask_encode` — `function pd_field_mask_encode( paths:Vector<string>):Result<String,int> {`
- `function pd_field_mask_decode` — `function pd_field_mask_decode(data:String) :Result<Vector<string>,int> {`
- `function pd_snake_to_camel` — `function pd_snake_to_camel(name:string):String {`
- `function pd_camel_to_snake` — `function pd_camel_to_snake(name:string):String {`
- `function pd_field_mask_json` — `function pd_field_mask_json(paths:Vector<string>) :Result<String,int> {`
- `function pd_json_int64` — `function pd_json_int64(value:long long):String {`
- `function pd_json_uint64` — `function pd_json_uint64(value:unsigned long long) :String {`
- `function pdi_strip_json_quotes` — `function pdi_strip_json_quotes(text:String):String {`
- `function pd_parse_json_int64` — `function pd_parse_json_int64(text:String) :Result<long long,int> {`
- `function pd_parse_json_uint64` — `function pd_parse_json_uint64(text:String) :Result<unsigned long long,int> {`
- `function pd_bytes_base64` — `function pd_bytes_base64(data:String,url_safe:bool, pad:bool):String {`
- `function pdi_base64_value` — `function pdi_base64_value(b:long long):long long {`
- `function pd_base64_bytes` — `function pd_base64_bytes(text:String) :Result<String,int> {`

## Methods

- `valid():bool`
- `clone():PdTimestamp`
- `encode():Result<String,int>`
- `decode(data:String) :Result<PdTimestamp,int>`
- `unix_nanos() :Result<long long,int>`
- `from_unix_nanos( value:long long):PdTimestamp`
- `valid():bool`
- `clone():PdDuration`
- `encode():Result<String,int>`
- `decode(data:String) :Result<PdDuration,int>`
- `total_nanos() :Result<long long,int>`
- `from_nanos( value:long long):PdDuration`
- `clone():PdAny`
- `type_name():String`
- `is_type(name:string):bool`
- `encode():Result<String,int>`
- `decode(data:String) :Result<PdAny,int>`
