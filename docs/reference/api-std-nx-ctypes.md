# `std/nx/ctypes.nx`

Import: `import "std/nx/ctypes.nx";` (or the `std:` form where documented in STDLIB.md/NUI.md/WEB.md).

Declarations: 9 top-level, 7 methods.

- `function ctypes_sizeof` — `function ctypes_sizeof(name:string):Result<long long,int> {`
- `function ctypes_alignment` — `function ctypes_alignment(name:string):Result<long long,int> {`
- `class PyCStringBuffer` — `class PyCStringBuffer {`
- `function ctypes_create_string_buffer` — `function ctypes_create_string_buffer(capacity:long long):Result<PyCStringBuffer,int> {`
- `function ctypes_create_string_buffer_init` — `function ctypes_create_string_buffer_init(init:String):PyCStringBuffer {`
- `function ctypes_pack_int32` — `function ctypes_pack_int32(value:long long):String {`
- `function ctypes_unpack_int32` — `function ctypes_unpack_int32(data:String):Result<long long,int> {`
- `function ctypes_pack_int64` — `function ctypes_pack_int64(value:long long):String {`
- `function ctypes_unpack_int64` — `function ctypes_unpack_int64(data:String):Result<long long,int> {`

## Methods

- `size():long long`
- `length():long long`
- `value():String`
- `raw():String`
- `set_value(text:String):Result<long long,int>`
- `set_byte(at:long long,b:unsigned char):Result<long long,int>`
- `byte_at(at:long long):Result<long long,int>`
