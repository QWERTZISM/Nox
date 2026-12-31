# `std/nx/array.nx`

Import: `import "std/nx/array.nx";` (or the `std:` form where documented in STDLIB.md/NUI.md/WEB.md).

Declarations: 2 top-level, 15 methods.

- `class PyArray` — `class PyArray {`
- `function array_array` — `function array_array(typecode:string):Result<PyArray,int> {`

## Methods

- `typecode():string`
- `itemsize():long long`
- `length():long long`
- `append_int(v:long long):Result<long long,int>`
- `append_double(v:double):Result<long long,int>`
- `get_int(i:long long):Result<long long,int>`
- `get_double(i:long long):Result<double,int>`
- `set_int(i:long long,v:long long):Result<long long,int>`
- `pop_int():Result<long long,int>`
- `tobytes():String`
- `frombytes(bytes:String):Result<long long,int>`
- `byteswap():void`
- `count_int(v:long long):long long`
- `index_int(v:long long):Result<long long,int>`
- `reverse():void`
