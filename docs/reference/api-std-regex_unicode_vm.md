# `std/regex_unicode_vm.nx`

Import: `import "std/regex_unicode_vm.nx";` (or the `std:` form where documented in STDLIB.md/NUI.md/WEB.md).

Declarations: 3 top-level, 24 methods.

- `class URegexMatch` — `class URegexMatch {`
- `class UnicodeRegex` — `class UnicodeRegex {`
- `function ure_expand` — `function ure_expand(repl:string,m:URegexMatch) :Option<String> {`

## Methods

- `clone():URegexMatch`
- `group0():String`
- `group(i:long long):Option<String>`
- `span(i:long long):Vector<long long>`
- `span_cp(i:long long) :Vector<long long>`
- `group_index(name:string):long long`
- `group_named(name:string) :Option<String>`
- `group_name(i:long long) :Option<String>`
- `groups():long long`
- `program_size():long long`
- `pattern():String`
- `last_error():long long`
- `group_index(name:string):long long`
- `group_name(i:long long) :Option<String>`
- `search_checked(text:String) :Result<Option<URegexMatch>,int>`
- `search_from(text:String,start:long long, anchored:long long):Option<URegexMatch>`
- `search(text:String):Option<URegexMatch>`
- `match_at(text:String) :Option<URegexMatch>`
- `fullmatch(text:String) :Option<URegexMatch>`
- `is_match(text:String):bool`
- `findall(text:String):Vector<String>`
- `sub(repl:string,text:String):String`
- `sub_count(repl:string,text:String, count:long long):String`
- `split(text:String):Vector<String>`
