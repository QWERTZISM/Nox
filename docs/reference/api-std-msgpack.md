# `std/msgpack.nx`

Import: `import "std/msgpack.nx";` (or the `std:` form where documented in STDLIB.md/NUI.md/WEB.md).

Declarations: 25 top-level, 39 methods.

- `function msgpack_max_input` — `function msgpack_max_input():long long {return 16777216;}`
- `function msgpack_max_depth` — `function msgpack_max_depth():long long {return 128;}`
- `function msgpack_kind_nil` — `function msgpack_kind_nil():long long {return 0;}`
- `function msgpack_kind_bool` — `function msgpack_kind_bool():long long {return 1;}`
- `function msgpack_kind_int` — `function msgpack_kind_int():long long {return 2;}`
- `function msgpack_kind_uint` — `function msgpack_kind_uint():long long {return 3;}`
- `function msgpack_kind_double` — `function msgpack_kind_double():long long {return 4;}`
- `function msgpack_kind_str` — `function msgpack_kind_str():long long {return 5;}`
- `function msgpack_kind_bin` — `function msgpack_kind_bin():long long {return 6;}`
- `function msgpack_kind_array` — `function msgpack_kind_array():long long {return 7;}`
- `function msgpack_kind_map` — `function msgpack_kind_map():long long {return 8;}`
- `function msgpack_kind_ext` — `function msgpack_kind_ext():long long {return 9;}`
- `function msgpacki_double_bits` — `function msgpacki_double_bits(v:double) :unsigned long long {`
- `function msgpacki_bits_double` — `function msgpacki_bits_double(u:unsigned long long) :double {`
- `function msgpacki_float_bits` — `function msgpacki_float_bits(v:double) :unsigned long long {`
- `function msgpacki_bits_float` — `function msgpacki_bits_float(u:unsigned long long) :double {`
- `function msgpacki_int_bits` — `function msgpacki_int_bits(v:long long) :unsigned long long {`
- `function msgpacki_bits_int` — `function msgpacki_bits_int(u:unsigned long long) :long long {`
- `function msgpacki_append_be` — `function msgpacki_append_be(out:String, value:unsigned long long,n:long long):String {`
- `function msgpacki_valid_utf8` — `function msgpacki_valid_utf8(data:String):bool {`
- `class MsgpackTimestamp` — `class MsgpackTimestamp {`
- `class MsgpackValue` — `class MsgpackValue {`
- `class MsgpackDecoder` — `class MsgpackDecoder {`
- `function msgpack_decode` — `function msgpack_decode(data:String) :Result<MsgpackValue,int> {`
- `function msgpack_validate` — `function msgpack_validate(data:String):bool {`

## Methods

- `nil_value():MsgpackValue`
- `from_bool(v:bool) :MsgpackValue`
- `from_int(v:long long) :MsgpackValue`
- `from_uint( v:unsigned long long):MsgpackValue`
- `from_double(v:double) :MsgpackValue`
- `from_float32(v:double) :MsgpackValue`
- `from_text(v:String) :MsgpackValue`
- `from_text_checked(v:String) :Result<MsgpackValue,int>`
- `from_bytes(v:String) :MsgpackValue`
- `array_value():MsgpackValue`
- `map_value():MsgpackValue`
- `from_ext(ext_type:long long, payload:String) :Result<MsgpackValue,int>`
- `timestamp(seconds:long long, nanos:long long) :Result<MsgpackValue,int>`
- `is_nil():bool`
- `length():long long`
- `as_bool():Result<bool,int>`
- `as_int() :Result<long long,int>`
- `as_uint() :Result<unsigned long long,int>`
- `as_double() :Result<double,int>`
- `as_text() :Result<String,int>`
- `as_bytes() :Result<String,int>`
- `as_timestamp() :Result<MsgpackTimestamp,int>`
- `append(value:MsgpackValue):bool`
- `put(key:MsgpackValue, value:MsgpackValue):bool`
- `put_raw(key:MsgpackValue, value:MsgpackValue):bool`
- `put_text(key:String, value:MsgpackValue):bool`
- `at(index:long long) :Option<MsgpackValue>`
- `value_at(index:long long) :Option<MsgpackValue>`
- `key_at(index:long long) :Option<MsgpackValue>`
- `get(key:MsgpackValue) :Option<MsgpackValue>`
- `get_text(key:string) :Option<MsgpackValue>`
- `clone():MsgpackValue`
- `encode():String`
- `encode_sorted():String`
- `describe():String`
- `position():long long`
- `remaining():long long`
- `at_end():bool`
- `parse_value() :Result<MsgpackValue,int>`
