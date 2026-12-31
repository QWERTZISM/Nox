# `std/nx/collections.nx`

Import: `import "std/nx/collections.nx";` (or the `std:` form where documented in STDLIB.md/NUI.md/WEB.md).

Declarations: 3 top-level, 19 methods.

- `class PyCounter` — `class PyCounter {`
- `class PyDeque` — `class PyDeque<T> {`
- `class PyDefaultDict` — `class PyDefaultDict<V> {`

## Methods

- `add(key:string):void`
- `add_by(key:string,amount:long long):void`
- `update(items:Vector<string>):void`
- `get(key:string):long long`
- `length():long long`
- `total():long long`
- `most_common(limit:long long):Vector<Vector<String>>`
- `subtract(other:PyCounter):void`
- `length():long long`
- `append(value:T):void`
- `appendleft(value:T):void`
- `pop():Option<T>`
- `popleft():Option<T>`
- `rotate(steps:long long):void`
- `clear():void`
- `get(key:string):V`
- `put(key:string,value:V):void`
- `contains(key:string):bool`
- `length():long long`
