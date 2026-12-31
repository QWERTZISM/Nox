# `std/nx/tomllib.nx`

Import: `import "std/nx/tomllib.nx";` (or the `std:` form where documented in STDLIB.md/NUI.md/WEB.md).

Declarations: 11 top-level, 3 methods.

- `function tomli_is_bare_key` — `function tomli_is_bare_key(b:unsigned char):bool {`
- `function tomli_path_join` — `function tomli_path_join(prefix:string,key:String):String {`
- `class TomlParser` — `class TomlParser {`
- `function tomllib_loads` — `function tomllib_loads(text:string) :Result<PyJsonValue,long long> {`
- `function tomllib_loads_owned` — `function tomllib_loads_owned(text:String) :Result<PyJsonValue,long long> {`
- `function tomli_bare_key_ok` — `function tomli_bare_key_ok(key:String):bool {`
- `function tomli_key_text` — `function tomli_key_text(key:String):String {`
- `function tomli_value_text` — `function tomli_value_text(value:PyJsonValue) :Result<String,int> {`
- `function tomli_is_table_array` — `function tomli_is_table_array(value:PyJsonValue):bool {`
- `class TomlEmitter` — `class TomlEmitter {`
- `function tomllib_dumps` — `function tomllib_dumps(value:PyJsonValue) :Result<String,int> {`

## Methods

- `parse_document() :Result<PyJsonValue,long long>`
- `finish():Result<String,int>`
- `emit_table(value:PyJsonValue, path:string):void`
