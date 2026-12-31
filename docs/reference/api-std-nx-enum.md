# `std/nx/enum.nx`

Import: `import "std/nx/enum.nx";` (or the `std:` form where documented in STDLIB.md/NUI.md/WEB.md).

Declarations: 5 top-level, 44 methods.

- `class PyEnumMember` — `class PyEnumMember {`
- `function pyi_enum_valid_name` — `function pyi_enum_valid_name(name:string):bool {`
- `class PyEnum` — `class PyEnum {`
- `class PyStrEnum` — `class PyStrEnum {`
- `class PyFlag` — `class PyFlag {`

## Methods

- `name():String`
- `value():long long`
- `clone():PyEnumMember`
- `clone():PyEnum`
- `name():String`
- `add_member(name:string,value:long long):Result<long long,int>`
- `add_auto(name:string):Result<long long,int>`
- `has_name(name:string):bool`
- `has_value(value:long long):bool`
- `is_alias(name:string):bool`
- `length():long long`
- `value_of(name:string):Result<long long,int>`
- `name_of_value(value:long long):Result<String,int>`
- `canonical_name(name:string):Result<String,int>`
- `member(name:string):Result<PyEnumMember,int>`
- `member_from_value(value:long long):Result<PyEnumMember,int>`
- `members():Vector<PyEnumMember>`
- `member_names():Vector<String>`
- `all_names():Vector<String>`
- `member_values():Vector<long long>`
- `str_of(name:string):Result<String,int>`
- `repr_of(name:string):Result<String,int>`
- `clone():PyStrEnum`
- `name():String`
- `add_member(name:string,value:string):Result<long long,int>`
- `add_auto(name:string):Result<long long,int>`
- `length():long long`
- `value_of(name:string):Result<String,int>`
- `name_of_value(value:string):Result<String,int>`
- `has_name(name:string):bool`
- `has_value(value:string):bool`
- `member_names():Vector<String>`
- `str_of(name:string):Result<String,int>`
- `repr_of(name:string):Result<String,int>`
- `clone():PyFlag`
- `name():String`
- `add_member(name:string,value:long long):Result<long long,int>`
- `add_auto(name:string):Result<long long,int>`
- `value_of(name:string):Result<long long,int>`
- `combine(names:Vector<string>):Result<long long,int>`
- `has_flag(combined:long long,name:string):Result<bool,int>`
- `decompose(combined:long long):Result<Vector<String>,int>`
- `repr_of_value(combined:long long):Result<String,int>`
- `str_of_value(combined:long long):Result<String,int>`
