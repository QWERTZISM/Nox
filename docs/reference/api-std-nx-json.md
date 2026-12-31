# `std/nx/json.nx`

Import: `import "std/nx/json.nx";` (or the `std:` form where documented in STDLIB.md/NUI.md/WEB.md).

Declarations: 16 top-level, 23 methods.

- `function pyi_json_key_hash` — `function pyi_json_key_hash(text:string):unsigned long long {`
- `class PyJsonValue` — `class PyJsonValue {`
- `function json_null` — `function json_null():PyJsonValue {return PyJsonValue.null_value();}`
- `function json_bool` — `function json_bool(v:bool):PyJsonValue {return PyJsonValue.from_bool(v);}`
- `function json_int` — `function json_int(v:long long):PyJsonValue {return PyJsonValue.from_int(v);}`
- `function json_double` — `function json_double(v:double):PyJsonValue {return PyJsonValue.from_double(v);}`
- `function json_string` — `function json_string(v:String):PyJsonValue {`
- `function json_array` — `function json_array():PyJsonValue {return PyJsonValue.array_value();}`
- `function json_object` — `function json_object():PyJsonValue {return PyJsonValue.object_value();}`
- `class PyJsonParser` — `class PyJsonParser {`
- `function json_loads` — `function json_loads(text:string):Result<PyJsonValue,long long> {`
- `function json_loads_owned` — `function json_loads_owned(text:String):Result<PyJsonValue,long long> {`
- `function pyi_json_escaped` — `function pyi_json_escaped(text:String,ensure_ascii:bool):String {`
- `function json_dumps` — `function json_dumps(value:PyJsonValue):String {`
- `function json_dumps_utf8` — `function json_dumps_utf8(value:PyJsonValue):String {`
- `function json_dumps_indent` — `function json_dumps_indent(value:PyJsonValue,indent:long long):String {`

## Methods

- `null_value():PyJsonValue`
- `from_bool(v:bool):PyJsonValue`
- `from_int(v:long long):PyJsonValue`
- `from_double(v:double):PyJsonValue`
- `from_string(v:String):PyJsonValue`
- `array_value():PyJsonValue`
- `object_value():PyJsonValue`
- `is_null():bool`
- `length():long long`
- `as_bool():Result<bool,int>`
- `as_int():Result<long long,int>`
- `as_double():Result<double,int>`
- `as_string():Result<String,int>`
- `append(value:PyJsonValue):void`
- `put(key:String,value:PyJsonValue):void`
- `get(key:string):Option<PyJsonValue>`
- `at(index:long long):Option<PyJsonValue>`
- `value_at(index:long long):Option<PyJsonValue>`
- `key_at(index:long long):Option<String>`
- `keys_clone():Vector<String>`
- `clone():PyJsonValue`
- `dumps_inner(ensure_ascii:bool,indent:long long,level:long long):String`
- `parse():Result<PyJsonValue,long long>`
