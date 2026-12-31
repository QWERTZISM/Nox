# `std/string_ops.nx`

Import: `import "std/string_ops.nx";` (or the `std:` form where documented in STDLIB.md/NUI.md/WEB.md).

Declarations: 17 top-level, 0 methods.

- `function split_byte` — `function split_byte(text:string,delimiter:unsigned char):Vector<string> {`
- `function ascii_case` — `function ascii_case(text:string,upper:bool):string {`
- `function ascii_upper` — `function ascii_upper(text:string):string {return ascii_case(text,true);}`
- `function ascii_lower` — `function ascii_lower(text:string):string {return ascii_case(text,false);}`
- `function replace_first` — `function replace_first(text:string,needle:string,replacement:string):string {`
- `function str_upper` — `function str_upper(text:string):string {`
- `function str_lower` — `function str_lower(text:string):string {`
- `function str_strip` — `function str_strip(text:string):string {`
- `function str_title` — `function str_title(text:string):string {`
- `function str_capitalize` — `function str_capitalize(text:string):string {`
- `function str_replace` — `function str_replace(text:string,old:string,replacement:string):string {`
- `function str_find` — `function str_find(text:string,needle:string):long long {`
- `function str_count` — `function str_count(text:string,needle:string):long long {`
- `function str_startswith` — `function str_startswith(text:string,prefix:string):bool {`
- `function str_endswith` — `function str_endswith(text:string,suffix:string):bool {`
- `function str_split` — `function str_split(text:string,sep:string):Vector<String> {`
- `function str_join` — `function str_join(sep:string,parts:Vector<string>):string {`
