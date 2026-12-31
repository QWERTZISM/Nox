# `std/search.nx`

Import: `import "std/search.nx";` (or the `std:` form where documented in STDLIB.md/NUI.md/WEB.md).

Declarations: 9 top-level, 23 methods.

- `function searchi_max_suffix` — `function searchi_max_suffix(needle:String,reverse:bool):long long {`
- `function searchi_period` — `function searchi_period(needle:String):long long {`
- `class PreparedSearch` — `class PreparedSearch {`
- `function search_prepare` — `function search_prepare(needle:String):PreparedSearch {`
- `function search_find` — `function search_find(text:String,needle:String):long long {`
- `function search_find_byte` — `function search_find_byte(text:String,byte:unsigned char, start:long long):long long {`
- `function search_find_any_byte` — `function search_find_any_byte(text:String,set:String, start:long long):long long {`
- `class AhoCorasick` — `class AhoCorasick {`
- `function searchi_sort_matches` — `function searchi_sort_matches(matches:Vector<long long>) :Vector<long long> {`

## Methods

- `prepare(needle:String):PreparedSearch`
- `prepare_text(needle:string):PreparedSearch`
- `clone():PreparedSearch`
- `needle_length():long long`
- `critical_position():long long`
- `period_length():long long`
- `is_periodic_case():bool`
- `find_in(text:String,start:long long) :long long`
- `contains_in(text:String):bool`
- `find_all_in(text:String):Vector<long long>`
- `find_all_overlapping_in(text:String) :Vector<long long>`
- `count_in(text:String):long long`
- `replace_in(text:String, replacement:String):String`
- `pattern_count():long long`
- `is_built():bool`
- `pattern_length(id:long long):long long`
- `add(pattern:String):Result<long long,int>`
- `add_text(pattern:string):Result<long long,int>`
- `build():void`
- `find_all(text:String) :Result<Vector<long long>,int>`
- `find_first(text:String) :Result<Vector<long long>,int>`
- `count_matches(text:String) :Result<long long,int>`
- `replace_all(text:String, replacements:Vector<String>):Result<String,int>`
