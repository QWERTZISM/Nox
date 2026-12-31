# `std/cbor.nx`

Import: `import "std/cbor.nx";` (or the `std:` form where documented in STDLIB.md/NUI.md/WEB.md).

Declarations: 24 top-level, 32 methods.

- `function cbori_double_bits` — `function cbori_double_bits(v:double):unsigned long long {`
- `function cbori_bits_double` — `function cbori_bits_double(u:unsigned long long):double {`
- `function cbori_float_bits` — `function cbori_float_bits(v:double):unsigned long long {`
- `function cbori_bits_float` — `function cbori_bits_float(u:unsigned long long):double {`
- `function cbori_head` — `function cbori_head(major:long long, argument:unsigned long long):String {`
- `function cbori_valid_utf8` — `function cbori_valid_utf8(data:String):bool {`
- `function cbori_float16_value` — `function cbori_float16_value(word_bits:long long):double {`
- `function cbori_double_to_float16` — `function cbori_double_to_float16(v:double):long long {`
- `class CborValue` — `class CborValue {`
- `function cbori_key_after` — `function cbori_key_after(a:String,b:String):bool {`
- `function cbor_null` — `function cbor_null():CborValue {return CborValue.null_value();}`
- `function cbor_bool` — `function cbor_bool(v:bool):CborValue {`
- `function cbor_int` — `function cbor_int(v:long long):CborValue {`
- `function cbor_double` — `function cbor_double(v:double):CborValue {`
- `function cbor_text` — `function cbor_text(v:String):CborValue {`
- `function cbor_bytes` — `function cbor_bytes(v:String):CborValue {`
- `function cbor_array` — `function cbor_array():CborValue {return CborValue.array_value();}`
- `function cbor_map` — `function cbor_map():CborValue {return CborValue.map_value();}`
- `function cbor_encode` — `function cbor_encode(value:CborValue):String {`
- `class CborDecoder` — `class CborDecoder {`
- `function cbor_decode` — `function cbor_decode(data:String):Result<CborValue,int> {`
- `function cbor_decode_prefix` — `function cbor_decode_prefix(data:String) :Result<CborValue,int> {`
- `function cbor_from_json` — `function cbor_from_json(value:PyJsonValue):CborValue {`
- `function cbor_to_json` — `function cbor_to_json(value:CborValue) :Result<PyJsonValue,int> {`

## Methods

- `null_value():CborValue`
- `from_bool(v:bool):CborValue`
- `from_int(v:long long):CborValue`
- `from_double(v:double):CborValue`
- `from_text(v:String):CborValue`
- `from_bytes(v:String):CborValue`
- `array_value():CborValue`
- `map_value():CborValue`
- `tagged(tag:long long, inner:CborValue):CborValue`
- `simple(v:long long):CborValue`
- `is_null():bool`
- `length():long long`
- `as_bool():Result<bool,int>`
- `as_int():Result<long long,int>`
- `as_double():Result<double,int>`
- `as_text():Result<String,int>`
- `as_bytes():Result<String,int>`
- `append(value:CborValue):void`
- `put(key:CborValue,value:CborValue):void`
- `put_text(key:String,value:CborValue):void`
- `at(index:long long):Option<CborValue>`
- `value_at(index:long long):Option<CborValue>`
- `key_at(index:long long):Option<CborValue>`
- `get(key:CborValue):Option<CborValue>`
- `get_text(key:string):Option<CborValue>`
- `tagged_inner():Option<CborValue>`
- `clone():CborValue`
- `encode():String`
- `encode_deterministic():String`
- `diagnostic():String`
- `position():long long`
- `parse_value():Result<CborValue,int>`
