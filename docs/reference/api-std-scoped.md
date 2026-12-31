# `std/scoped.nx`

Import: `import "std/scoped.nx";` (or the `std:` form where documented in STDLIB.md/NUI.md/WEB.md).

Declarations: 3 top-level, 7 methods.

- `class ScopedOutcome` — `class ScopedOutcome { public let first_error:long long;`
- `class ScopedTasks` — `class ScopedTasks { private let group:ErrGroup; private let results:SyncMap<long long,long long>;`
- `class Obligation` — `class Obligation<T> { private let value:Option<T>; private let armed:bool; private let name:String;`

## Methods

- `with_timeout(parent:Context, runtime:AsyncRuntime,timeout_ms:long long) :ScopedTasks`
- `set_limit(limit:long long):void`
- `spawn(job:ErrJob):long long`
- `try_spawn(job:ErrJob):long long`
- `wait():ScopedOutcome`
- `consume():T`
- `discharge():void`
