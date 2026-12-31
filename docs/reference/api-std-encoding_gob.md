# `std/encoding_gob.nx`

Import: `import "std/encoding_gob.nx";` (or the `std:` form where documented in STDLIB.md/NUI.md/WEB.md).

Declarations: 34 top-level, 37 methods.

- `class BinaryOrder` — `class BinaryOrder {`
- `function binary_big_endian` — `function binary_big_endian():BinaryOrder {return BinaryOrder(true);}`
- `function binary_little_endian` — `function binary_little_endian():BinaryOrder {`
- `function binary_size` — `function binary_size(format:string):Result<long long,int> {`
- `function binary_put_uvarint` — `function binary_put_uvarint(value:unsigned long long):String {`
- `function binary_put_varint` — `function binary_put_varint(value:long long):String {`
- `class VarintRead` — `class VarintRead {`
- `function binary_get_uvarint` — `function binary_get_uvarint(data:String,pos:long long) :Result<VarintRead,int> {`
- `function binary_get_varint` — `function binary_get_varint(data:String,pos:long long) :Result<VarintRead,int> {`
- `class GobValue` — `class GobValue {`
- `function gob_bool` — `function gob_bool(value:bool):GobValue {`
- `function gob_int` — `function gob_int(value:long long):GobValue {`
- `function gob_uint` — `function gob_uint(value:unsigned long long):GobValue {`
- `function gob_float` — `function gob_float(value:double):GobValue {`
- `function gob_string` — `function gob_string(value:string):GobValue {`
- `function gob_bytes` — `function gob_bytes(value:String):GobValue {`
- `function gob_slice` — `function gob_slice():GobValue {return GobValue(6);}`
- `function gob_slice_of` — `function gob_slice_of(exemplar:GobValue):GobValue {`
- `function gob_map` — `function gob_map():GobValue {`
- `function gob_map_of` — `function gob_map_of(key_exemplar:GobValue, value_exemplar:GobValue):GobValue {`
- `function gob_struct` — `function gob_struct(name:string):GobValue {`
- `class GobReprParser` — `class GobReprParser {`
- `function gob_parse_repr` — `function gob_parse_repr(text:String):Result<GobValue,int> {`
- `function gob_type_key` — `function gob_type_key(value:GobValue):String {`
- `function gob_exemplar` — `function gob_exemplar(value:GobValue,first:bool):GobValue {`
- `function gob_predefined_id` — `function gob_predefined_id(kind:long long):long long {`
- `function enc_gob_uint_bytes` — `function enc_gob_uint_bytes(value:unsigned long long):String {`
- `function enc_gob_int_bytes` — `function enc_gob_int_bytes(value:long long):String {`
- `function enc_gob_framed_bytes` — `function enc_gob_framed_bytes(data:String):String {`
- `function enc_gob_float_wire` — `function enc_gob_float_wire(value:double):unsigned long long {`
- `function enc_gob_float_from_wire` — `function enc_gob_float_from_wire(wire:unsigned long long):double {`
- `class GobEncoder` — `class GobEncoder {`
- `function enc_gob_sorted` — `function enc_gob_sorted(keys:Vector<String>):Vector<String> {`
- `function gob_encode` — `function gob_encode(value:GobValue):Result<String,int> {`

## Methods

- `put_u16(value:unsigned long long):String`
- `put_u32(value:unsigned long long):String`
- `put_u64(value:unsigned long long):String`
- `put_i16(value:long long):String`
- `put_i32(value:long long):String`
- `put_i64(value:long long):String`
- `put_f32(value:double):String`
- `put_f64(value:double):String`
- `get_u16(data:String,pos:long long) :Result<unsigned long long,int>`
- `get_u32(data:String,pos:long long) :Result<unsigned long long,int>`
- `get_u64(data:String,pos:long long) :Result<unsigned long long,int>`
- `get_i16(data:String,pos:long long) :Result<long long,int>`
- `get_i32(data:String,pos:long long) :Result<long long,int>`
- `get_i64(data:String,pos:long long) :Result<long long,int>`
- `get_f32(data:String,pos:long long) :Result<double,int>`
- `get_f64(data:String,pos:long long) :Result<double,int>`
- `as_string():String`
- `struct_name():String`
- `length():long long`
- `set_text(value:String):void`
- `set_name(value:String):void`
- `set_hints(first:String,second:String):void`
- `hint_first():String`
- `hint_second():String`
- `append(value:GobValue):void`
- `put(key:string,value:GobValue):void`
- `field(name:string,value:GobValue):void`
- `key_at(i:long long):String`
- `at(i:long long):Option<GobValue>`
- `get(key:string):Option<GobValue>`
- `keys_clone():Vector<String>`
- `clone():GobValue`
- `is_zero():bool`
- `repr():String`
- `parse():GobValue`
- `take_output():String`
- `encode(value:GobValue):Result<long long,int>`
