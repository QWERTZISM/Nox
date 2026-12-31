# `std/parse.nx`

Import: `import "std/parse.nx";` (or the `std:` form where documented in STDLIB.md/NUI.md/WEB.md).

Declarations: 12 top-level, 0 methods.

- `function parse_i64` — `function parse_i64(text:string):ResultInt {`
- `function parse_u64` — `function parse_u64(text:string):Result<unsigned long long,int> {`
- `function parse_i32` — `function parse_i32(text:string):Result<int,int> {`
- `function parse_u32` — `function parse_u32(text:string):Result<unsigned int,int> {`
- `function format_i64` — `function format_i64(value:long long):String {`
- `function format_u64` — `function format_u64(value:unsigned long long):String {`
- `function format_i32` — `function format_i32(value:int):String { return format_i64((long long)value); }`
- `function format_u32` — `function format_u32(value:unsigned int):String { return format_u64((unsigned long long)value); }`
- `function format_f64` — `function format_f64(value:double):String {`
- `function parse_f64` — `function parse_f64(text:string):Result<double,int> { return pyi_parse_double(text); }`
- `function format_f32` — `function format_f32(value:float):String {`
- `function parse_f32` — `function parse_f32(text:string):Result<float,int> {`
