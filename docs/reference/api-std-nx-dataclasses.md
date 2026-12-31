# `std/nx/dataclasses.nx`

Import: `import "std/nx/dataclasses.nx";` (or the `std:` form where documented in STDLIB.md/NUI.md/WEB.md).

Declarations: 9 top-level, 46 methods.

- `class PyField` — `class PyField {`
- `function dataclasses_field` — `function dataclasses_field(name:string,type_name:string):PyField {`
- `function dataclasses_field_default` — `function dataclasses_field_default(name:string,type_name:string,default_text:string):PyField {`
- `function dataclasses_field_options` — `function dataclasses_field_options(name:string,type_name:string,default_text:string,has_default:bool,repr_flag:bool,compare_flag:bool,init_flag:bool):PyField {`
- `class PyDataclass` — `class PyDataclass {`
- `function dataclasses_is_dataclass` — `function dataclasses_is_dataclass(schema:PyDataclass):bool {`
- `function dataclasses_make_dataclass` — `function dataclasses_make_dataclass(type_name:string,field_names:Vector<string>,field_types:Vector<string>):Result<PyDataclass,int> {`
- `class PyDataclassInstance` — `class PyDataclassInstance {`
- `function dataclasses_instance` — `function dataclasses_instance(schema:PyDataclass):PyDataclassInstance {`

## Methods

- `clone():PyField`
- `name():String`
- `type_text():String`
- `default_value():Option<String>`
- `has_default_value():bool`
- `in_repr():bool`
- `in_compare():bool`
- `in_init():bool`
- `clone():PyDataclass`
- `set_frozen(frozen:bool):void`
- `is_frozen():bool`
- `name():String`
- `is_dataclass():bool`
- `add_field(field:PyField):Result<long long,int>`
- `add_simple_field(name:string,type_name:string):Result<long long,int>`
- `add_default_field(name:string,type_name:string,default_text:string):Result<long long,int>`
- `field_count():long long`
- `field_names_list():Vector<String>`
- `fields():Vector<PyField>`
- `has_field(name:string):bool`
- `field_index(name:string):long long`
- `field_name_at(i:long long):string`
- `field_default_at(i:long long):string`
- `field_has_default_at(i:long long):bool`
- `field_repr_at(i:long long):bool`
- `field_compare_at(i:long long):bool`
- `field_init_at(i:long long):bool`
- `clone():PyDataclassInstance`
- `restore_value(index:long long,value:string,present:bool):void`
- `type_name():String`
- `schema_clone():PyDataclass`
- `set(name:string,value_text:string):Result<long long,int>`
- `set_i64(name:string,value:long long):Result<long long,int>`
- `set_double(name:string,value:double):Result<long long,int>`
- `set_bool(name:string,value:bool):Result<long long,int>`
- `set_text(name:string,value:string):Result<long long,int>`
- `get(name:string):Result<String,int>`
- `value_at(index:long long):Result<String,int>`
- `validate():Result<long long,int>`
- `repr_text():String`
- `eq(other:PyDataclassInstance):bool`
- `astuple_text():Vector<String>`
- `asdict_keys():Vector<String>`
- `asdict_values():Vector<String>`
- `replace(name:string,value_text:string):Result<PyDataclassInstance,int>`
- `force_set(name:string,value_text:string):void`
