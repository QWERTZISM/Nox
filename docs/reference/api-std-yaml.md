# `std/yaml.nx`

Import: `import "std/yaml.nx";` (or the `std:` form where documented in STDLIB.md/NUI.md/WEB.md).

Declarations: 11 top-level, 10 methods.

- `class YamlCodec` — `class YamlCodec {`
- `function yaml_codec` — `function yaml_codec():YamlCodec {return YamlCodec();}`
- `function yaml_load` — `function yaml_load(text:string):Result<PyJsonValue,int> {`
- `function yaml_load_all` — `function yaml_load_all(text:string):Result<PyJsonValue,int> {`
- `function yaml_dump` — `function yaml_dump(value:PyJsonValue):Result<String,int> {`
- `function yaml_dump_all` — `function yaml_dump_all(value:PyJsonValue) :Result<String,int> {`
- `function yl_float_text` — `function yl_float_text(v:double):String {`
- `function yl_plain_safe` — `function yl_plain_safe(text:String):bool {`
- `function yl_double_quoted` — `function yl_double_quoted(text:String):String {`
- `function yl_string_text` — `function yl_string_text(text:String):String {`
- `function yl_scalar_text` — `function yl_scalar_text(value:PyJsonValue):String {`

## Methods

- `last_error():String`
- `set_alias_cap(cap:long long):void`
- `set_duplicate_last_wins(allow:bool):void`
- `clone():YamlCodec`
- `load(text:string) :Result<PyJsonValue,int>`
- `load_all(text:string) :Result<PyJsonValue,int>`
- `load_owned(text:String) :Result<PyJsonValue,int>`
- `load_all_owned(text:String) :Result<PyJsonValue,int>`
- `dump(value:PyJsonValue) :Result<String,int>`
- `dump_all(value:PyJsonValue) :Result<String,int>`
