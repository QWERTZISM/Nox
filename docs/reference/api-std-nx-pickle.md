# `std/nx/pickle.nx`

Import: `import "std/nx/pickle.nx";` (or the `std:` form where documented in STDLIB.md/NUI.md/WEB.md).

Declarations: 7 top-level, 23 methods.

- `class PyPickleDoc` — `class PyPickleDoc {`
- `function pyi3_double_bits` — `function pyi3_double_bits(value:double):unsigned long long {`
- `function pyi3_bits_double` — `function pyi3_bits_double(pattern:unsigned long long):double {`
- `function pickle_dumps` — `function pickle_dumps(doc:PyPickleDoc,root:long long):String {`
- `function pickle_protocol` — `function pickle_protocol():long long {return 2;}`
- `class PyPickleParser` — `class PyPickleParser {`
- `function pickle_loads` — `function pickle_loads(data:String):Result<PyPickleDoc,int> {`

## Methods

- `none():long long`
- `boolean(value:bool):long long`
- `integer(value:long long):long long`
- `floating(value:double):long long`
- `text(value:String):long long`
- `bytes(value:String):long long`
- `list():long long`
- `dict():long long`
- `append(parent:long long,child:long long):void`
- `set(dict_id:long long,key:String, child:long long):void`
- `entry(key:String):long long`
- `clone():PyPickleDoc`
- `set_root(id:long long):void`
- `root():long long`
- `node_count():long long`
- `kind(id:long long):long long`
- `int_value(id:long long):long long`
- `double_value(id:long long):double`
- `text_value(id:long long):String`
- `child_count(id:long long):long long`
- `child_at(id:long long,index:long long):long long`
- `write_node(id:long long, depth:long long):String`
- `parse():Result<PyPickleDoc,int>`
