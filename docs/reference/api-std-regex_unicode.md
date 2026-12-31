# `std/regex_unicode.nx`

Import: `import "std/regex_unicode.nx";` (or the `std:` form where documented in STDLIB.md/NUI.md/WEB.md).

Declarations: 7 top-level, 0 methods.

- `function ure_compile` — `function ure_compile(pattern:string) :Result<UnicodeRegex,int> {`
- `function ure_compile_flags` — `function ure_compile_flags(pattern:string,flags:long long) :Result<UnicodeRegex,int> {`
- `function ure_compile_owned` — `function ure_compile_owned(pattern:String,flags:long long) :Result<UnicodeRegex,int> {`
- `function ure_search` — `function ure_search(pattern:string,text:string) :Result<Option<URegexMatch>,int> {`
- `function ure_is_match` — `function ure_is_match(pattern:string,text:string) :Result<bool,int> {`
- `function ure_fullmatch` — `function ure_fullmatch(pattern:string,text:string) :Result<Option<URegexMatch>,int> {`
- `function ure_escape` — `function ure_escape(text:string):String {`
