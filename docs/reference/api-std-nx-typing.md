# `std/nx/typing.nx`

Import: `import "std/nx/typing.nx";` (or the `std:` form where documented in STDLIB.md/NUI.md/WEB.md).

Declarations: 30 top-level, 17 methods.

- `enum PyTypeTag` — `enum PyTypeTag {`
- `function typing_tag_name` — `function typing_tag_name(tag:PyTypeTag):string {`
- `function typing_tag_from_name` — `function typing_tag_from_name(name:string):Result<PyTypeTag,int> {`
- `function typing_type_name_i64` — `function typing_type_name_i64(value:long long):string {return "int";}`
- `function typing_type_name_double` — `function typing_type_name_double(value:double):string {return "float";}`
- `function typing_type_name_bool` — `function typing_type_name_bool(value:bool):string {return "bool";}`
- `function typing_type_name_text` — `function typing_type_name_text(value:string):string {return "str";}`
- `function typing_isinstance_bool` — `function typing_isinstance_bool(value:bool,tag:PyTypeTag):bool {`
- `function typing_isinstance_i64` — `function typing_isinstance_i64(value:long long,tag:PyTypeTag):bool {`
- `function typing_isinstance_double` — `function typing_isinstance_double(value:double,tag:PyTypeTag):bool {`
- `function typing_isinstance_text` — `function typing_isinstance_text(value:string,tag:PyTypeTag):bool {`
- `function typing_isinstance_list_i64` — `function typing_isinstance_list_i64(values:Vector<long long>,tag:PyTypeTag):bool {`
- `class PyTypeHint` — `class PyTypeHint {`
- `function pyi_typing_split_args` — `function pyi_typing_split_args(text:string):Vector<string> {`
- `function pyi_typing_is_ident` — `function pyi_typing_is_ident(text:string):bool {`
- `function typing_parse_hint` — `function typing_parse_hint(text:string):Result<PyTypeHint,int> {`
- `function typing_canonical_hint` — `function typing_canonical_hint(text:string):Result<String,int> {`
- `function typing_get_origin` — `function typing_get_origin(text:string):Result<Option<String>,int> {`
- `function typing_get_args` — `function typing_get_args(text:string):Result<Vector<String>,int> {`
- `function typing_is_optional_hint` — `function typing_is_optional_hint(text:string):Result<bool,int> {`
- `function pyi_typing_hint_accepts` — `function pyi_typing_hint_accepts(hint:PyTypeHint,tag:PyTypeTag):bool {`
- `function typing_check_i64` — `function typing_check_i64(value:long long,hint_text:string):Result<long long,int> {`
- `function typing_check_double` — `function typing_check_double(value:double,hint_text:string):Result<double,int> {`
- `function typing_check_bool` — `function typing_check_bool(value:bool,hint_text:string):Result<bool,int> {`
- `function typing_check_text` — `function typing_check_text(value:string,hint_text:string):Result<String,int> {`
- `function typing_check_list_i64` — `function typing_check_list_i64(values:Vector<long long>,hint_text:string):Result<Vector<long long>,int> {`
- `function typing_cast_i64` — `function typing_cast_i64(value:long long,hint_text:string):long long {`
- `function typing_cast_text` — `function typing_cast_text(value:string,hint_text:string):String {`
- `class PyTypeVar` — `class PyTypeVar {`
- `class PyNewType` — `class PyNewType {`

## Methods

- `clone():PyTypeHint`
- `origin_name():String`
- `is_optional():bool`
- `args():Vector<String>`
- `render():String`
- `base_tag():PyTypeTag`
- `clone():PyTypeVar`
- `add_constraint(hint_text:string):void`
- `name():String`
- `bound_text():String`
- `constraint_count():long long`
- `repr_text():String`
- `clone():PyNewType`
- `name():String`
- `supertype_text():String`
- `call_i64(value:long long):long long`
- `call_text(value:string):String`
