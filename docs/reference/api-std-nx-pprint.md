# `std/nx/pprint.nx`

Import: `import "std/nx/pprint.nx";` (or the `std:` form where documented in STDLIB.md/NUI.md/WEB.md).

Declarations: 21 top-level, 0 methods.

- `function pprint_repr_text` — `function pprint_repr_text(text:string):String {`
- `function pprint_repr_i64` — `function pprint_repr_i64(value:long long):String {`
- `function pprint_repr_double` — `function pprint_repr_double(value:double):String {`
- `function pprint_repr_bool` — `function pprint_repr_bool(value:bool):String {`
- `function pprint_repr_none` — `function pprint_repr_none():String {return String.from("None");}`
- `function pyi_pprint_join` — `function pyi_pprint_join(entries:Vector<string>,open_text:string,close_text:string,width:long long,indent:long long):String {`
- `function pprint_pformat_strings` — `function pprint_pformat_strings(items:Vector<string>,width:long long):String {`
- `function pprint_pformat_strings_default` — `function pprint_pformat_strings_default(items:Vector<string>):String {`
- `function pprint_pformat_i64s` — `function pprint_pformat_i64s(items:Vector<long long>,width:long long):String {`
- `function pprint_pformat_doubles` — `function pprint_pformat_doubles(items:Vector<double>,width:long long):String {`
- `function pprint_pformat_bools` — `function pprint_pformat_bools(items:Vector<bool>,width:long long):String {`
- `function pprint_pformat_tuple_i64s` — `function pprint_pformat_tuple_i64s(items:Vector<long long>,width:long long):String {`
- `function pprint_pformat_tuple_strings` — `function pprint_pformat_tuple_strings(items:Vector<string>,width:long long):String {`
- `function pprint_pformat_set_i64s` — `function pprint_pformat_set_i64s(items:Vector<long long>,width:long long):String {`
- `function pyi_pprint_sorted_indexes` — `function pyi_pprint_sorted_indexes(keys:Vector<string>,sort_keys:bool):Vector<long long> {`
- `function pprint_pformat_string_map` — `function pprint_pformat_string_map(keys:Vector<string>,values:Vector<string>,width:long long,sort_keys:bool):String {`
- `function pprint_pformat_string_i64_map` — `function pprint_pformat_string_i64_map(keys:Vector<string>,values:Vector<long long>,width:long long,sort_keys:bool):String {`
- `function pprint_pformat_i64_string_map` — `function pprint_pformat_i64_string_map(keys:Vector<long long>,values:Vector<string>,width:long long):String {`
- `function pprint_pprint_strings` — `function pprint_pprint_strings(items:Vector<string>,width:long long):void {`
- `function pprint_pprint_i64s` — `function pprint_pprint_i64s(items:Vector<long long>,width:long long):void {`
- `function pprint_pprint_string_i64_map` — `function pprint_pprint_string_i64_map(keys:Vector<string>,values:Vector<long long>,width:long long):void {`
