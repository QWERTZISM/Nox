# `std/json_codec.nx`

Import: `import "std/json_codec.nx";` (or the `std:` form where documented in STDLIB.md/NUI.md/WEB.md).

Declarations: 21 top-level, 38 methods.

- `function jc_type_name` — `function jc_type_name(kind:long long):string {`
- `function jc_kind_ok` — `function jc_kind_ok(kind:string):bool {`
- `function jc_path_field` — `function jc_path_field(path:String,name:string):String {`
- `function jc_path_index` — `function jc_path_index(path:String,index:long long):String {`
- `function jc_scalar_count` — `function jc_scalar_count(text:String):long long {`
- `function jc_has_nonfinite` — `function jc_has_nonfinite(text:String):bool {`
- `function yl_starts_jc` — `function yl_starts_jc(text:String,prefix:string):bool {`
- `function jc_root_names` — `function jc_root_names(name:string):Vector<string> {`
- `function jc_root_strict` — `function jc_root_strict():Vector<long long> {`
- `class JsonCodec` — `class JsonCodec {`
- `function json_codec` — `function json_codec(name:string):JsonCodec {`
- `class JsonObjectBuilder` — `class JsonObjectBuilder {`
- `function json_object_builder` — `function json_object_builder():JsonObjectBuilder {`
- `function jc_has` — `function jc_has(value:PyJsonValue,name:string):bool {`
- `function jc_get` — `function jc_get(value:PyJsonValue,name:string) :Result<PyJsonValue,int> {`
- `function jc_get_int` — `function jc_get_int(value:PyJsonValue,name:string) :Result<long long,int> {`
- `function jc_get_float` — `function jc_get_float(value:PyJsonValue,name:string) :Result<double,int> {`
- `function jc_get_string` — `function jc_get_string(value:PyJsonValue,name:string) :Result<String,int> {`
- `function jc_get_bool` — `function jc_get_bool(value:PyJsonValue,name:string) :Result<bool,int> {`
- `function jc_get_array` — `function jc_get_array(value:PyJsonValue,name:string) :Result<PyJsonValue,int> {`
- `function jc_get_object` — `function jc_get_object(value:PyJsonValue,name:string) :Result<PyJsonValue,int> {`

## Methods

- `root_spec():long long`
- `spec_count():long long`
- `field_count():long long`
- `last_error():String`
- `set_strict_unknown(strict:bool):void`
- `spec_strict_unknown(spec:long long, strict:bool):bool`
- `add_spec(name:string):long long`
- `field(spec:long long,name:string, kind:string):long long`
- `optional_field(spec:long long,name:string, kind:string):long long`
- `field_default(spec:long long,name:string, kind:string,default_json:string):long long`
- `field_renamed(spec:long long,name:string, wire:string,kind:string):long long`
- `object_field(spec:long long,name:string, child:long long):long long`
- `array_field(spec:long long,name:string, elem_kind:string):long long`
- `array_object_field(spec:long long, name:string,child:long long):long long`
- `field_elem(index:long long,elem_kind:string, child:long long):bool`
- `field_nullable(index:long long, nullable:bool):bool`
- `field_required(index:long long, required:bool):bool`
- `field_range(index:long long,lo:long long, hi:long long):bool`
- `field_length(index:long long, min_len:long long,max_len:long long):bool`
- `field_choices(index:long long, choices_json:string):bool`
- `clone():JsonCodec`
- `validate_spec():Result<long long,int>`
- `validate(spec:long long, value:PyJsonValue):Result<PyJsonValue,int>`
- `decode_value( value:PyJsonValue):Result<PyJsonValue,int>`
- `decode(text:string) :Result<PyJsonValue,int>`
- `decode_owned(text:String) :Result<PyJsonValue,int>`
- `encode(value:PyJsonValue) :Result<String,int>`
- `encode_utf8(value:PyJsonValue) :Result<String,int>`
- `encode_indent(value:PyJsonValue, indent:long long):Result<String,int>`
- `encode_spec(spec:long long, value:PyJsonValue):Result<String,int>`
- `set_value(name:string, field_value:PyJsonValue):void`
- `set_int(name:string,v:long long):void`
- `set_float(name:string,v:double):void`
- `set_string(name:string,v:string):void`
- `set_string_owned(name:string, v:String):void`
- `set_bool(name:string,v:bool):void`
- `set_null(name:string):void`
- `build():PyJsonValue`
