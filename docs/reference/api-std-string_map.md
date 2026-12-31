# `std/string_map.nx`

Import: `import "std/string_map.nx";` (or the `std:` form where documented in STDLIB.md/NUI.md/WEB.md).

Declarations: 1 top-level, 22 methods.

- `class StringMap` — `class StringMap<V> {`

## Methods

- `length():long long`
- `is_empty():bool`
- `indices():IndexIterator`
- `key_bytes():long long`
- `stored_key_bytes():long long`
- `key_at(i:long long):String`
- `value_at(i:long long):V`
- `reserve(entries:long long):void`
- `reserve_key_bytes(total:long long):void`
- `contains_text(text:string):bool`
- `get_text(text:string):Option<V>`
- `get_or_text(text:string, fallback:V):V`
- `put_text(text:string,value:V):bool`
- `contains(key:String):bool`
- `get(key:String):Option<V>`
- `get_or(key:String,fallback:V):V`
- `put(key:String,value:V):bool`
- `take_text(text:string):Option<V>`
- `remove_text(text:string):bool`
- `take(key:String):Option<V>`
- `remove(key:String):bool`
- `clear():void`
