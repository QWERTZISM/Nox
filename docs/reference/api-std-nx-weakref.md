# `std/nx/weakref.nx`

Import: `import "std/nx/weakref.nx";` (or the `std:` form where documented in STDLIB.md/NUI.md/WEB.md).

Declarations: 3 top-level, 6 methods.

- `class PyWeakRegistry` — `class PyWeakRegistry {`
- `function weakref_noop` — `function weakref_noop(index:long long):void {}`
- `function weakref_registry` — `function weakref_registry():PyWeakRegistry {`

## Methods

- `ref(id:long long,name:string):long long`
- `ref_with_finalizer(id:long long,name:string, cb:PyThreadTarget):long long`
- `get(handle:long long):Option<long long>`
- `alive_count():long long`
- `invalidate(id:long long):long long`
- `name_of(handle:long long):string`
