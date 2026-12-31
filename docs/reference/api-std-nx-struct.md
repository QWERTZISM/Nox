# `std/nx/struct.nx`

Import: `import "std/nx/struct.nx";` (or the `std:` form where documented in STDLIB.md/NUI.md/WEB.md).

Declarations: 15 top-level, 1 methods.

- `class PyStructValue` — `class PyStructValue {`
- `function struct_int` — `function struct_int(v:long long):PyStructValue {`
- `function struct_double` — `function struct_double(v:double):PyStructValue {`
- `function struct_bytes` — `function struct_bytes(v:String):PyStructValue {`
- `function pyi_struct_size` — `function pyi_struct_size(c:unsigned char):long long {`
- `function struct_calcsize` — `function struct_calcsize(format:string):Result<long long,int> {`
- `function pyi_signed_to_u64` — `function pyi_signed_to_u64(v:long long):unsigned long long {`
- `function pyi_double_bits` — `function pyi_double_bits(v:double):unsigned long long {`
- `function pyi_bits_double` — `function pyi_bits_double(u:unsigned long long):double {`
- `function pyi_float_bits` — `function pyi_float_bits(v:float):unsigned long long {`
- `function pyi_bits_float` — `function pyi_bits_float(u:unsigned long long):double {`
- `function struct_pack` — `function struct_pack(format:string,values:Vector<PyStructValue>):Result<String,int> {`
- `function pyi_read_int_bytes` — `function pyi_read_int_bytes(data:String,pos:long long,size:long long,big:bool):unsigned long long {`
- `function pyi_u64_to_signed` — `function pyi_u64_to_signed(u:unsigned long long,size:long long,signed:bool):long long {`
- `function struct_unpack` — `function struct_unpack(format:string,data:String):Result<Vector<PyStructValue>,int> {`

## Methods

- `bytes_clone():String`
