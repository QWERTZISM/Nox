# `std/regex_linear.nx`

Import: `import "std/regex_linear.nx";` (or the `std:` form where documented in STDLIB.md/NUI.md/WEB.md).

Declarations: 17 top-level, 16 methods.

- `function linear_flag_ignorecase` — `function linear_flag_ignorecase():long long {return 2;}`
- `function linear_flag_multiline` — `function linear_flag_multiline():long long {return 8;}`
- `function linear_flag_dotall` — `function linear_flag_dotall():long long {return 16;}`
- `function lineari_is_word` — `function lineari_is_word(b:unsigned char):bool {`
- `function lineari_kind_matches` — `function lineari_kind_matches(kind:long long,b:unsigned char):bool {`
- `function lineari_lower` — `function lineari_lower(b:unsigned char):unsigned char {`
- `function lineari_upper` — `function lineari_upper(b:unsigned char):unsigned char {`
- `class LinearMatch` — `class LinearMatch {`
- `class LinearRegex` — `class LinearRegex {`
- `function lineari_expand` — `function lineari_expand(repl:string,m:LinearMatch):String {`
- `class LinearCompiler` — `class LinearCompiler {`
- `function lineari_posix_ranges` — `function lineari_posix_ranges(name:string):Vector<long long> {`
- `function linear_compile` — `function linear_compile(pattern:string) :Result<LinearRegex,int> {`
- `function linear_compile_flags` — `function linear_compile_flags(pattern:string,flags:long long) :Result<LinearRegex,int> {`
- `function linear_search` — `function linear_search(pattern:string,text:string) :Result<Option<LinearMatch>,int> {`
- `function linear_is_match` — `function linear_is_match(pattern:string,text:string) :Result<bool,int> {`
- `function linear_escape` — `function linear_escape(text:string):String {`

## Methods

- `clone():LinearMatch`
- `group0():String`
- `group(i:long long):Option<String>`
- `span(i:long long):Vector<long long>`
- `groups():long long`
- `program_size():long long`
- `pattern():String`
- `search_from(text:String,start:long long, anchored:long long):Option<LinearMatch>`
- `search(text:String):Option<LinearMatch>`
- `match_at(text:String):Option<LinearMatch>`
- `fullmatch(text:String):Option<LinearMatch>`
- `is_match(text:String):bool`
- `findall(text:String):Vector<String>`
- `sub(repl:string,text:String):String`
- `split(text:String):Vector<String>`
- `compile(pattern:String,flags:long long) :Result<LinearRegex,int>`
