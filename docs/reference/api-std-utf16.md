# `std/utf16.nx`

Import: `import "std/utf16.nx";` (or the `std:` form where documented in STDLIB.md/NUI.md/WEB.md).

Declarations: 31 top-level, 2 methods.

- `function utf16_max_input` — `function utf16_max_input():long long {return 16777216;}`
- `class Utf16Error` — `class Utf16Error {`
- `function utf16i_err` — `function utf16i_err<T>(code:long long,pos:long long, message:string):Result<T,Utf16Error> {`
- `function utf16i_decode_text` — `function utf16i_decode_text(data:String,wtf8:bool) :Result<Vector<long long>,Utf16Error> {`
- `function utf16i_append_utf8` — `function utf16i_append_utf8(out:String,cp:long long):String {`
- `function utf16i_append_unit` — `function utf16i_append_unit(out:String,unit:long long, big_endian:bool):String {`
- `function utf16i_encode_cps` — `function utf16i_encode_cps(cps:Vector<long long>, big_endian:bool,bom:bool,wtf8:bool) :Result<String,Utf16Error> {`
- `class Utf16iReader` — `class Utf16iReader {`
- `function utf16i_decode_units` — `function utf16i_decode_units(data:String, big_endian:bool,wtf8:bool) :Result<Vector<long long>,Utf16Error> {`
- `function utf16_encode` — `function utf16_encode(data:String,big_endian:bool, bom:bool):Result<String,Utf16Error> {`
- `function utf16_encode_le` — `function utf16_encode_le(data:String) :Result<String,Utf16Error> {`
- `function utf16_encode_be` — `function utf16_encode_be(data:String) :Result<String,Utf16Error> {`
- `function utf16_decode` — `function utf16_decode(data:String,big_endian:bool) :Result<String,Utf16Error> {`
- `function utf16_decode_le` — `function utf16_decode_le(data:String) :Result<String,Utf16Error> {`
- `function utf16_decode_be` — `function utf16_decode_be(data:String) :Result<String,Utf16Error> {`
- `function utf16_encode_auto` — `function utf16_encode_auto(data:String) :Result<String,Utf16Error> {`
- `function utf16_decode_auto` — `function utf16_decode_auto(data:String) :Result<String,Utf16Error> {`
- `function utf16_encode_wtf8` — `function utf16_encode_wtf8(data:String,big_endian:bool, bom:bool):Result<String,Utf16Error> {`
- `function utf16_decode_to_wtf8` — `function utf16_decode_to_wtf8(data:String, big_endian:bool):Result<String,Utf16Error> {`
- `function utf16_validate_wtf8` — `function utf16_validate_wtf8(data:String):bool {`
- `function utf16_encode_codepoints` — `function utf16_encode_codepoints( cps:Vector<long long>,big_endian:bool,bom:bool) :Result<String,Utf16Error> {`
- `function utf16_decode_codepoints` — `function utf16_decode_codepoints(data:String, big_endian:bool) :Result<Vector<long long>,Utf16Error> {`
- `function utf16_units` — `function utf16_units(data:String,big_endian:bool) :Result<Vector<long long>,Utf16Error> {`
- `function utf16_from_units` — `function utf16_from_units(units:Vector<long long>, big_endian:bool,bom:bool) :Result<String,Utf16Error> {`
- `function utf16_validate` — `function utf16_validate(data:String,big_endian:bool) :bool {`
- `function utf16_first_invalid` — `function utf16_first_invalid(data:String, big_endian:bool):long long {`
- `function utf16_count_codepoints` — `function utf16_count_codepoints(data:String, big_endian:bool):Result<long long,Utf16Error> {`
- `function utf16_unit_count` — `function utf16_unit_count(data:String) :Result<long long,Utf16Error> {`
- `function utf16_is_high_surrogate` — `function utf16_is_high_surrogate(unit:long long):bool {`
- `function utf16_is_low_surrogate` — `function utf16_is_low_surrogate(unit:long long):bool {`
- `function utf16_is_surrogate` — `function utf16_is_surrogate(unit:long long):bool {`

## Methods

- `length():long long`
- `unit_at(i:long long) :long long`
