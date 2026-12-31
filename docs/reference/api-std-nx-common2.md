# `std/nx/common2.nx`

Import: `import "std/nx/common2.nx";` (or the `std:` form where documented in STDLIB.md/NUI.md/WEB.md).

Declarations: 18 top-level, 18 methods.

- `class PyHeaders` — `class PyHeaders {`
- `function pyi2_split` — `function pyi2_split(text:string,delim:unsigned char):Vector<string> {`
- `function pyi2_lines` — `function pyi2_lines(text:string):Vector<string> {`
- `function pyi2_join` — `function pyi2_join(parts:Vector<string>,sep:string):String {`
- `function pyi2_parse_uint` — `function pyi2_parse_uint(text:string):long long {`
- `function pyi2_parse_int` — `function pyi2_parse_int(text:string):Result<long long,int> {`
- `function pyi2_crc32_update` — `function pyi2_crc32_update(crc:unsigned long long,data:String):unsigned long long {`
- `function pyi2_crc32` — `function pyi2_crc32(data:String):unsigned long long {`
- `function pyi2_adler32` — `function pyi2_adler32(data:String):unsigned long long {`
- `function pyi2_get_u16le` — `function pyi2_get_u16le(data:String,at:long long):long long {`
- `function pyi2_get_u32le` — `function pyi2_get_u32le(data:String,at:long long):unsigned long long {`
- `function pyi2_get_u16be` — `function pyi2_get_u16be(data:String,at:long long):long long {`
- `function pyi2_get_u32be` — `function pyi2_get_u32be(data:String,at:long long):unsigned long long {`
- `function pyi2_u16le_bytes` — `function pyi2_u16le_bytes(value:long long):String {`
- `function pyi2_u32le_bytes` — `function pyi2_u32le_bytes(value:unsigned long long):String {`
- `function pyi2_u16be_bytes` — `function pyi2_u16be_bytes(value:long long):String {`
- `function pyi2_u32be_bytes` — `function pyi2_u32be_bytes(value:unsigned long long):String {`
- `function pyi2_strerror` — `function pyi2_strerror(code:int):string {`

## Methods

- `add(name:string,value:string):void`
- `add_owned(name:String,value:String):void`
- `add_range(source:String,name_lo:long long, name_hi:long long, val_lo:long long, val_hi:long long):void`
- `from_parts(blob:String, spans:Vector<long long>):PyHeaders`
- `set(name:string,value:string):void`
- `remove(name:string):void`
- `get(name:string):Option<String>`
- `get_or(name:string,fallback:string):String`
- `get_all(name:string):Vector<String>`
- `value_contains(name:string, needle:string):bool`
- `contains(name:string):bool`
- `length():long long`
- `clear():void`
- `name_at(i:long long):string`
- `value_at(i:long long):string`
- `assign_from(other:PyHeaders):void`
- `clone():PyHeaders`
- `to_text():String`
