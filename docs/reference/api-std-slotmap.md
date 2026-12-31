# `std/slotmap.nx`

Import: `import "std/slotmap.nx";` (or the `std:` form where documented in STDLIB.md/NUI.md/WEB.md).

Declarations: 5 top-level, 22 methods.

- `function slotmap_generation_max` — `function slotmap_generation_max():long long {`
- `struct SlotKey` — `struct SlotKey {`
- `function slot_key_null` — `function slot_key_null():SlotKey {return SlotKey(-1,0);}`
- `class SlotMapValue` — `class SlotMapValue<T> {`
- `class SlotMap` — `class SlotMap<T> {`

## Methods

- `peek():T`
- `take_value():T`
- `length():long long`
- `is_empty():bool`
- `slot_count():long long`
- `vacant_count():long long`
- `contains(key:SlotKey):bool`
- `get(key:SlotKey):Option<T>`
- `get_or(key:SlotKey,fallback:T):T`
- `reserve(entries:long long):void`
- `insert(value:T):SlotKey`
- `take(key:SlotKey):Option<T>`
- `erase(key:SlotKey):bool`
- `remove(key:SlotKey):bool`
- `replace(key:SlotKey,value:T):Option<T>`
- `update(key:SlotKey,value:T):bool`
- `indices():IndexIterator`
- `key_at(dense:long long):SlotKey`
- `value_at(dense:long long):T`
- `keys():Vector<SlotKey>`
- `clear():void`
- `validate():bool`
