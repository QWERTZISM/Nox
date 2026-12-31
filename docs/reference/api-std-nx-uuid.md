# `std/nx/uuid.nx`

Import: `import "std/nx/uuid.nx";` (or the `std:` form where documented in STDLIB.md/NUI.md/WEB.md).

Declarations: 10 top-level, 8 methods.

- `class PyUuid` — `class PyUuid {`
- `function pyi2_uuid_from_bytes` — `function pyi2_uuid_from_bytes(bytes:String,version:long long):PyUuid {`
- `function uuid_uuid4` — `function uuid_uuid4():Result<PyUuid,int> {`
- `function uuid_namespace_dns` — `function uuid_namespace_dns():PyUuid {`
- `function uuid_namespace_url` — `function uuid_namespace_url():PyUuid {`
- `function uuid_namespace_oid` — `function uuid_namespace_oid():PyUuid {`
- `function uuid_namespace_x500` — `function uuid_namespace_x500():PyUuid {`
- `function uuid_uuid5` — `function uuid_uuid5(namespace:PyUuid,name:string):PyUuid {`
- `function uuid_uuid3` — `function uuid_uuid3(namespace:PyUuid,name:string):PyUuid {`
- `function uuid_parse` — `function uuid_parse(text:string):Result<PyUuid,int> {`

## Methods

- `clone():PyUuid`
- `bytes_value():String`
- `version():long long`
- `hex():String`
- `to_string():String`
- `urn():String`
- `equals(other:PyUuid):bool`
- `int_value():String`
