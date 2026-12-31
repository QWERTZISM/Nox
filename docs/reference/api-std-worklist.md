# `std/worklist.nx`

Import: `import "std/worklist.nx";` (or the `std:` form where documented in STDLIB.md/NUI.md/WEB.md).

Declarations: 3 top-level, 40 methods.

- `class IdSet` — `class IdSet<T> {`
- `class WorklistExpansion` — `class WorklistExpansion<T> {`
- `class Worklist` — `class Worklist<T> {`

## Methods

- `length():long long`
- `is_empty():bool`
- `contains(item:T):bool`
- `index_of(item:T):long long`
- `insert(item:T):bool`
- `remove(item:T):bool`
- `items():Vector<T>`
- `at(index:long long) :Option<T>`
- `clear():void`
- `clone():IdSet<T>`
- `add(item:T,priority:long long) :void`
- `add_fifo(item:T):void`
- `length():long long`
- `is_empty():bool`
- `item_at(index:long long):T`
- `priority_at(index:long long) :long long`
- `with_dedup(dedup:bool) :Worklist<T>`
- `dedup_enabled():bool`
- `length():long long`
- `is_empty():bool`
- `visited_count():long long`
- `inserted_count():long long`
- `upgraded_count():long long`
- `kept_count():long long`
- `suppressed_count():long long`
- `popped_count():long long`
- `is_visited(item:T):bool`
- `is_pending(item:T):bool`
- `push(item:T,priority:long long) :long long`
- `push_fifo(item:T):long long`
- `peek():Option<T>`
- `peek_priority() :Option<long long>`
- `pop():Option<T>`
- `pending_in_order() :Vector<T>`
- `visited_items():Vector<T>`
- `forget(item:T):bool`
- `reset_visited():void`
- `clear_pending():void`
- `clear():void`
- `run<F>(step:F,max_steps:long long) :Result<long long,int>`
