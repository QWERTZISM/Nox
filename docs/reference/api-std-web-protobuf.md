# `std/web/protobuf.nx`

Import: `import "std/web/protobuf.nx";` (or the `std:` form where documented in STDLIB.md/NUI.md/WEB.md).

Declarations: 27 top-level, 53 methods.

- `function pb_wire_varint` — `function pb_wire_varint():long long {return 0;}`
- `function pb_wire_fixed64` — `function pb_wire_fixed64():long long {return 1;}`
- `function pb_wire_length` — `function pb_wire_length():long long {return 2;}`
- `function pb_wire_start_group` — `function pb_wire_start_group():long long {return 3;}`
- `function pb_wire_end_group` — `function pb_wire_end_group():long long {return 4;}`
- `function pb_wire_fixed32` — `function pb_wire_fixed32():long long {return 5;}`
- `function pb_zigzag32` — `function pb_zigzag32(value:long long):unsigned long long {`
- `function pb_unzigzag32` — `function pb_unzigzag32(value:unsigned long long):long long {`
- `function pb_zigzag64` — `function pb_zigzag64(value:long long):unsigned long long {`
- `function pb_unzigzag64` — `function pb_unzigzag64(value:unsigned long long):long long {`
- `function pb_i64_bits` — `function pb_i64_bits(value:long long):unsigned long long {`
- `function pb_bits_i64` — `function pb_bits_i64(value_bits:unsigned long long):long long {`
- `function pb_bits_i32` — `function pb_bits_i32(value_bits:unsigned long long):long long {`
- `function pb_double_bits` — `function pb_double_bits(value:double):unsigned long long {`
- `function pb_bits_double` — `function pb_bits_double(value_bits:unsigned long long):double {`
- `function pb_float_bits` — `function pb_float_bits(value:double):unsigned long long {`
- `function pb_bits_float` — `function pb_bits_float(value_bits:unsigned long long):double {`
- `class PbWriter` — `class PbWriter {`
- `class PbTag` — `class PbTag {`
- `class PbReader` — `class PbReader {`
- `class PbField` — `class PbField {`
- `function pb_decode_all` — `function pb_decode_all(data:String) :Result<Vector<PbField>,int> {`
- `function pb_encode_fields` — `function pb_encode_fields(fields:Vector<PbField>):String {`
- `function pb_encode_varint` — `function pb_encode_varint(value:unsigned long long):String {`
- `function pb_hex` — `function pb_hex(data:String):String {`
- `function pb_from_hex` — `function pb_from_hex(text:string):String {`
- `function pb_hex_digit` — `function pb_hex_digit(b:unsigned char):long long {`

## Methods

- `length():long long`
- `finish():String`
- `peek():String`
- `raw(data:String):void`
- `varint(value:unsigned long long):void`
- `tag(field:long long,wire:long long):void`
- `int32_field(field:long long, value:long long):void`
- `int64_field(field:long long, value:long long):void`
- `uint32_field(field:long long, value:unsigned long long):void`
- `uint64_field(field:long long, value:unsigned long long):void`
- `sint32_field(field:long long, value:long long):void`
- `sint64_field(field:long long, value:long long):void`
- `bool_field(field:long long,value:bool):void`
- `fixed32_field(field:long long, value:unsigned long long):void`
- `fixed64_field(field:long long, value:unsigned long long):void`
- `sfixed32_field(field:long long, value:long long):void`
- `sfixed64_field(field:long long, value:long long):void`
- `float_field(field:long long, value:double):void`
- `double_field(field:long long, value:double):void`
- `bytes_field(field:long long, value:String):void`
- `string_field(field:long long, value:String):void`
- `message_field(field:long long, value:String):void`
- `packed_varints( field:long long, values:Vector<unsigned long long>):void`
- `packed_sint64(field:long long, values:Vector<long long>):void`
- `packed_sint32(field:long long, values:Vector<long long>):void`
- `packed_int64(field:long long, values:Vector<long long>):void`
- `packed_fixed32( field:long long, values:Vector<unsigned long long>):void`
- `packed_fixed64( field:long long, values:Vector<unsigned long long>):void`
- `packed_double(field:long long, values:Vector<double>):void`
- `packed_float(field:long long, values:Vector<double>):void`
- `position():long long`
- `remaining():long long`
- `eof():bool`
- `bytes_between(lo:long long, hi:long long):String`
- `varint():Result<unsigned long long,int>`
- `tag():Result<PbTag,int>`
- `fixed32():Result<unsigned long long,int>`
- `fixed64():Result<unsigned long long,int>`
- `float_value():Result<double,int>`
- `double_value():Result<double,int>`
- `bytes():Result<String,int>`
- `skip(wire:long long):Result<long long,int>`
- `packed_varints(data:String) :Result<Vector<unsigned long long>,int>`
- `packed_fixed32(data:String) :Result<Vector<unsigned long long>,int>`
- `packed_fixed64(data:String) :Result<Vector<unsigned long long>,int>`
- `clone():PbField`
- `as_int64():long long`
- `as_int32():long long`
- `as_sint64():long long`
- `as_sint32():long long`
- `as_bool():bool`
- `as_double():double`
- `as_float():double`
