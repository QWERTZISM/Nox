# `std/slog_attr.nx`

Import: `import "std/slog_attr.nx";` (or the `std:` form where documented in STDLIB.md/NUI.md/WEB.md).

Declarations: 33 top-level, 3 methods.

- `function slog_LEVEL_DEBUG` — `function slog_LEVEL_DEBUG():long long {return -4;}`
- `function slog_LEVEL_INFO` — `function slog_LEVEL_INFO():long long {return 0;}`
- `function slog_LEVEL_WARN` — `function slog_LEVEL_WARN():long long {return 4;}`
- `function slog_LEVEL_ERROR` — `function slog_LEVEL_ERROR():long long {return 8;}`
- `function slog_level_name` — `function slog_level_name(level:long long):String {`
- `function slog_parse_level` — `function slog_parse_level(text:string):Result<long long,int> {`
- `class SlogAttr` — `class SlogAttr {`
- `function slog_string` — `function slog_string(key:string,value:string):SlogAttr {`
- `function slog_string_owned` — `function slog_string_owned(key:string,value:String):SlogAttr {`
- `function slog_int` — `function slog_int(key:string,value:long long):SlogAttr {`
- `function slog_float` — `function slog_float(key:string,value:double):SlogAttr {`
- `function slog_bool` — `function slog_bool(key:string,value:bool):SlogAttr {`
- `function slog_duration_ns` — `function slog_duration_ns(key:string,value:long long):SlogAttr {`
- `function slog_duration_ms` — `function slog_duration_ms(key:string,value:long long):SlogAttr {`
- `function slog_time_ns` — `function slog_time_ns(key:string,value:long long):SlogAttr {`
- `function slog_group` — `function slog_group(key:string,attrs:Vector<SlogAttr>):SlogAttr {`
- `function slog_no_attrs` — `function slog_no_attrs():Vector<SlogAttr> {`
- `function slogi_attr_encode` — `function slogi_attr_encode(attr:SlogAttr):String {`
- `function slogi_attrs_encode` — `function slogi_attrs_encode(attrs:Vector<SlogAttr>):String {`
- `class SlogiCursor` — `class SlogiCursor {`
- `function slogi_attr_decode` — `function slogi_attr_decode(cursor:SlogiCursor):SlogAttr {`
- `function slogi_attrs_decode` — `function slogi_attrs_decode(encoded:string):Vector<SlogAttr> {`
- `function slogi_sep` — `function slogi_sep(byte:unsigned char):string {`
- `function slogi_pad` — `function slogi_pad(value:long long,width:long long):String {`
- `function slog_time_text` — `function slog_time_text(unix_ns:long long):String {`
- `function slog_duration_text` — `function slog_duration_text(ns:long long):String {`
- `function slogi_float_is_finite` — `function slogi_float_is_finite(value:double):bool {`
- `function slog_float_json` — `function slog_float_json(value:double):String {`
- `function slogi_utf8_len` — `function slogi_utf8_len(text:string,at:long long):long long {`
- `function slog_json_string` — `function slog_json_string(text:string):String {`
- `function slog_json_string_owned` — `function slog_json_string_owned(text:String):String {`
- `function slogi_needs_quote` — `function slogi_needs_quote(text:string):bool {`
- `function slog_text_value` — `function slog_text_value(text:string):String {`

## Methods

- `clone():SlogAttr`
- `read_int(delim:unsigned char):long long`
- `read_text(count:long long):string`
