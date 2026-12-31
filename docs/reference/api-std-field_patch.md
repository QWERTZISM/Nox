# `std/field_patch.nx`

Import: `import "std/field_patch.nx";` (or the `std:` form where documented in STDLIB.md/NUI.md/WEB.md).

Declarations: 12 top-level, 59 methods.

- `function field_patch_omit_state` — `function field_patch_omit_state():long long {return 0;}`
- `function field_patch_clear_state` — `function field_patch_clear_state():long long {return 1;}`
- `function field_patch_value_state` — `function field_patch_value_state():long long {return 2;}`
- `function patch_kind_int` — `function patch_kind_int():long long {return 0;}`
- `function patch_kind_double` — `function patch_kind_double():long long {return 1;}`
- `function patch_kind_bool` — `function patch_kind_bool():long long {return 2;}`
- `function patch_kind_text` — `function patch_kind_text():long long {return 3;}`
- `class FieldPatch` — `class FieldPatch<T> {`
- `class PatchEntries` — `class PatchEntries {`
- `function patchi_entries_from_json` — `function patchi_entries_from_json(data:String) :Result<PatchEntries,int> {`
- `class PatchRecord` — `class PatchRecord {`
- `class RecordPatch` — `class RecordPatch {`

## Methods

- `omit():FieldPatch<T>`
- `clear():FieldPatch<T>`
- `of(value:T):FieldPatch<T>`
- `from_option( mentioned:bool,value:Option<T>) :FieldPatch<T>`
- `state_code():long long`
- `is_omit():bool`
- `is_clear():bool`
- `is_value():bool`
- `apply(current:Option<T>) :Option<T>`
- `take_value():Option<T>`
- `value_or(fallback:T):T`
- `merge(other:FieldPatch<T>) :FieldPatch<T>`
- `map<U,F>(f:F):FieldPatch<U>`
- `length():long long`
- `index_of(name:string) :long long`
- `set_entry(name:string, state:long long,kind:long long, int_value:long long,double_value:double, bool_value:bool,text_value:string):bool`
- `remove(name:string):bool`
- `clone_entries() :PatchEntries`
- `replace_with( other:PatchEntries):void`
- `to_json(with_nulls:bool):String`
- `from_entries( entries:PatchEntries):PatchRecord`
- `length():long long`
- `is_empty():bool`
- `has(name:string):bool`
- `names():Vector<string>`
- `kind_of(name:string) :long long`
- `set_int(name:string, value:long long):bool`
- `set_double(name:string, value:double):bool`
- `set_bool(name:string, value:bool):bool`
- `set_text(name:string, value:string):bool`
- `remove(name:string):bool`
- `get_int(name:string) :Result<Option<long long>,int>`
- `get_double(name:string) :Result<Option<double>,int>`
- `get_bool(name:string) :Result<Option<bool>,int>`
- `get_text(name:string) :Result<Option<string>,int>`
- `clone():PatchRecord`
- `to_json():String`
- `from_json(data:String) :Result<PatchRecord,int>`
- `entries_ref():PatchEntries`
- `length():long long`
- `is_empty():bool`
- `names():Vector<string>`
- `state_of(name:string) :long long`
- `kind_of(name:string) :long long`
- `set_omit(name:string):bool`
- `set_clear(name:string):bool`
- `set_int(name:string, value:long long):bool`
- `set_double(name:string, value:double):bool`
- `set_bool(name:string, value:bool):bool`
- `set_text(name:string, value:string):bool`
- `remove(name:string):bool`
- `get_int(name:string) :Result<Option<long long>,int>`
- `get_text(name:string) :Result<Option<string>,int>`
- `clone():RecordPatch`
- `merge(other:RecordPatch) :RecordPatch`
- `apply_to(record:PatchRecord) :PatchRecord`
- `apply_strict(record:PatchRecord) :Result<PatchRecord,int>`
- `to_json():String`
- `from_json(data:String) :Result<RecordPatch,int>`
