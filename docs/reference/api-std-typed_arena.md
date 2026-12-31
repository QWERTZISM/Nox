# `std/typed_arena.nx`

Import: `import "std/typed_arena.nx";` (or the `std:` form where documented in STDLIB.md/NUI.md/WEB.md).

Declarations: 8 top-level, 32 methods.

- `function typed_arena_generation_max` — `function typed_arena_generation_max():long long {`
- `function arena_err_stale` — `function arena_err_stale():long long {return 1;}`
- `function arena_err_invalid` — `function arena_err_invalid():long long {return 2;}`
- `struct ArenaHandle` — `struct ArenaHandle {`
- `function arena_handle_null` — `function arena_handle_null():ArenaHandle {`
- `function arena_handle_size` — `function arena_handle_size():long long {`
- `class TypedArenaValue` — `class TypedArenaValue<T> {`
- `class TypedArena` — `class TypedArena<T> {`

## Methods

- `of(value:T):TypedArenaValue<T>`
- `is_live():bool`
- `peek():T`
- `take_value():T`
- `try_with_chunk_size( chunk_size:long long) :Result<TypedArena<T>,long long>`
- `with_chunk_size( chunk_size:long long):TypedArena<T>`
- `length():long long`
- `is_empty():bool`
- `slot_count():long long`
- `vacant_count():long long`
- `capacity():long long`
- `chunk_size():long long`
- `reset_count():long long`
- `total_allocs():long long`
- `element_size():long long`
- `validate_handle( handle:ArenaHandle):long long`
- `contains(handle:ArenaHandle) :bool`
- `reserve(entries:long long):void`
- `alloc(value:T):ArenaHandle`
- `get(handle:ArenaHandle):Option<T>`
- `get_or(handle:ArenaHandle, fallback:T):T`
- `take(handle:ArenaHandle):Option<T>`
- `take_checked(handle:ArenaHandle) :Result<T,long long>`
- `erase(handle:ArenaHandle):bool`
- `remove(handle:ArenaHandle):bool`
- `replace(handle:ArenaHandle,value:T) :Option<T>`
- `replace_checked(handle:ArenaHandle, value:T):Result<T,long long>`
- `update(handle:ArenaHandle,value:T) :bool`
- `keys():Vector<ArenaHandle>`
- `reset():void`
- `clear():void`
- `validate():bool`
