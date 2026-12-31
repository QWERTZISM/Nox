# `std/regex_unicode_core.nx`

Import: `import "std/regex_unicode_core.nx";` (or the `std:` form where documented in STDLIB.md/NUI.md/WEB.md).

Declarations: 26 top-level, 14 methods.

- `function ure_flag_ignorecase` — `function ure_flag_ignorecase():long long {return 2;}`
- `function ure_flag_multiline` — `function ure_flag_multiline():long long {return 8;}`
- `function ure_flag_dotall` — `function ure_flag_dotall():long long {return 16;}`
- `function ure_flag_ascii` — `function ure_flag_ascii():long long {return 256;}`
- `function ure_unicode_version` — `function ure_unicode_version():string {return "15.0.0";}`
- `class UreTables` — `class UreTables {`
- `function ure_name_segment` — `function ure_name_segment(blob:string,index:long long):String {`
- `function ure_name_count` — `function ure_name_count(blob:string):long long {`
- `function ure_loose_equal` — `function ure_loose_equal(a:String,b:String):bool {`
- `function ure_name_index` — `function ure_name_index(blob:string,name:String):long long {`
- `function ure_blob_segment` — `function ure_blob_segment(blob:String,index:long long):String {`
- `function ure_blob_name_index` — `function ure_blob_name_index(blob:String,name:string) :long long {`
- `class UreDecoded` — `class UreDecoded {`
- `function ure_decode` — `function ure_decode(text:String):UreDecoded {`
- `function ure_is_scalar` — `function ure_is_scalar(cp:long long):bool {`
- `function ure_category` — `function ure_category(cp:long long):String {`
- `function ure_script` — `function ure_script(cp:long long):String {`
- `function ure_simple_fold` — `function ure_simple_fold(cp:long long):long long {`
- `function ure_is_digit_cp` — `function ure_is_digit_cp(cp:long long):bool {`
- `function ure_is_word_cp` — `function ure_is_word_cp(cp:long long):bool {`
- `function ure_is_space_cp` — `function ure_is_space_cp(cp:long long):bool {`
- `function ure_category_major` — `function ure_category_major(cat_id:long long):long long {`
- `function ure_append_cp` — `function ure_append_cp(out:String,cp:long long):String {`
- `function ure_normalize_name` — `function ure_normalize_name(name:String):String {`
- `function ure_posix_ranges` — `function ure_posix_ranges(name:string):Vector<long long> {`
- `class UreClassBuilder` — `class UreClassBuilder {`

## Methods

- `create():UreTables`
- `category_id(cp:long long):long long`
- `script_id(cp:long long):long long`
- `in_prop(prop:long long, cp:long long):bool`
- `fold(cp:long long):long long`
- `fold_members(folded:long long) :Vector<long long>`
- `new_class(negate:bool):long long`
- `add_range(id:long long,lo:long long, hi:long long):void`
- `add_property(id:long long,kind:long long, prop_id:long long,negate:bool):void`
- `add_ranges(id:long long, ranges:Vector<long long>,negate:bool):void`
- `resolve_property(id:long long, spec:String,negate_outer:bool):void`
- `resolve_bare(id:long long, nvalue:String,negate:bool):bool`
- `resolve_category(id:long long, nvalue:String,negate:bool):bool`
- `resolve_script(id:long long, nvalue:String,negate:bool):bool`
