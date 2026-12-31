# `std/hashmap.nx`

Import: `import "std/hashmap.nx";` (or the `std:` form where documented in STDLIB.md/NUI.md/WEB.md).

Declarations: 1 top-level, 13 methods.

- `class HashMap` — `class HashMap<K,V> {`

## Methods

- `length():long long`
- `is_empty():bool`
- `indices():IndexIterator`
- `key_at(i:long long):K`
- `value_at(i:long long):V`
- `reserve(entries:long long):void`
- `contains(key:K):bool`
- `get(key:K):Option<V>`
- `get_or(key:K,fallback:V):V`
- `put(key:K,value:V):bool`
- `take(key:K):Option<V>`
- `remove(key:K):bool`
- `clear():void`
