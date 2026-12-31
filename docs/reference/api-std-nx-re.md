# `std/nx/re.nx`

Import: `import "std/nx/re.nx";` (or the `std:` form where documented in STDLIB.md/NUI.md/WEB.md).

Declarations: 18 top-level, 16 methods.

- `function re_flag_ignorecase` — `function re_flag_ignorecase():long long {return 2;}`
- `function re_flag_multiline` — `function re_flag_multiline():long long {return 8;}`
- `function re_flag_dotall` — `function re_flag_dotall():long long {return 16;}`
- `class PyMatch` — `class PyMatch {`
- `class PyRegex` — `class PyRegex {`
- `function pyi_re_is_word` — `function pyi_re_is_word(b:unsigned char):bool {`
- `function pyi_re_kind_matches` — `function pyi_re_kind_matches(kind:long long,b:unsigned char):bool {`
- `function pyi_re_expand` — `function pyi_re_expand(repl:string,m:PyMatch):String {`
- `class PyReCompiler` — `class PyReCompiler {`
- `function re_compile` — `function re_compile(pattern:string):Result<PyRegex,int> {`
- `function re_compile_flags` — `function re_compile_flags(pattern:string,flags:long long):Result<PyRegex,int> {`
- `function re_search` — `function re_search(pattern:string,text:string):Result<Option<PyMatch>,int> {`
- `function re_match` — `function re_match(pattern:string,text:string):Result<Option<PyMatch>,int> {`
- `function re_fullmatch` — `function re_fullmatch(pattern:string,text:string):Result<Option<PyMatch>,int> {`
- `function re_findall` — `function re_findall(pattern:string,text:string):Result<Vector<String>,int> {`
- `function re_sub` — `function re_sub(pattern:string,repl:string,text:string):Result<String,int> {`
- `function re_split` — `function re_split(pattern:string,text:string):Result<Vector<String>,int> {`
- `function re_escape` — `function re_escape(text:string):String {`

## Methods

- `clone():PyMatch`
- `group0():String`
- `group(i:long long):Option<String>`
- `span(i:long long):Vector<long long>`
- `groups():long long`
- `last_error():long long`
- `set_program(pkind:Vector<long long>,parg:Vector<long long>,px:Vector<long long>,py:Vector<long long>,classes:Vector<String>,flags:long long,groups:long long):void`
- `search_from(text:String,start:long long,anchored:long long):Option<PyMatch>`
- `search(text:String):Option<PyMatch>`
- `match_at(text:String):Option<PyMatch>`
- `fullmatch(text:String):Option<PyMatch>`
- `findall(text:String):Vector<String>`
- `sub(repl:string,text:String):String`
- `sub_count(repl:string,text:String,count:long long):String`
- `split(text:String):Vector<String>`
- `compile():Result<PyRegex,int>`
