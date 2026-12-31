# `std/set.nx`

Import: `import "std/set.nx";` (or the `std:` form where documented in STDLIB.md/NUI.md/WEB.md).

Declarations: 3 top-level, 34 methods.

- `class Set` — `class Set<T> {`
- `function set_from_map_keys` — `function set_from_map_keys<K,V>(map:HashMap<K,V>):Set<K> {`
- `function set_from_vector` — `function set_from_vector<T>(items:Vector<T>):Set<T> {`

## Methods

- `from_vector(items:Vector<T>):Set<T>`
- `length():long long`
- `is_empty():bool`
- `contains(value:T):bool`
- `insert(value:T):bool`
- `add(value:T):bool`
- `discard(value:T):bool`
- `remove(value:T):Result<long long,int>`
- `clear():void`
- `reserve(entries:long long):void`
- `clone():Set<T>`
- `indices():IndexIterator`
- `at(i:long long):T`
- `get(i:long long):Option<T>`
- `to_vector():Vector<T>`
- `extend(items:Vector<T>):void`
- `pop():Option<T>`
- `try_pop():Result<T,int>`
- `union(other:Set<T>):Set<T>`
- `intersection(other:Set<T>):Set<T>`
- `difference(other:Set<T>):Set<T>`
- `symmetric_difference( other:Set<T>):Set<T>`
- `update(other:Set<T>):void`
- `intersection_update(other:Set<T>):void`
- `difference_update(other:Set<T>):void`
- `symmetric_difference_update( other:Set<T>):void`
- `retain_all(other:Set<T>):void`
- `remove_all(other:Set<T>):void`
- `is_subset(other:Set<T>):bool`
- `is_superset(other:Set<T>):bool`
- `is_proper_subset( other:Set<T>):bool`
- `is_proper_superset( other:Set<T>):bool`
- `is_disjoint(other:Set<T>):bool`
- `equals(other:Set<T>):bool`
