# `std/btree.nx`

Import: `import "std/btree.nx";` (or the `std:` form where documented in STDLIB.md/NUI.md/WEB.md).

Declarations: 7 top-level, 57 methods.

- `function btree_max_keys` — `function btree_max_keys():long long {return 11;}`
- `function btree_min_keys` — `function btree_min_keys():long long {return 5;}`
- `class BTreeValue` — `class BTreeValue<V> {`
- `class BTreePair` — `class BTreePair<K,V> {`
- `class BTreeKeyCursor` — `class BTreeKeyCursor<K> {`
- `class BTreeMap` — `class BTreeMap<K,V> {`
- `class BTreeSet` — `class BTreeSet<K> {`

## Methods

- `peek():V`
- `take_value():V`
- `has_next():bool`
- `remaining():long long`
- `next():Option<K>`
- `length():long long`
- `is_empty():bool`
- `node_count():long long`
- `height():long long`
- `contains_key(key:K):bool`
- `get(key:K):Option<V>`
- `get_or(key:K,fallback:V):V`
- `first_key():Option<K>`
- `last_key():Option<K>`
- `rank(key:K):long long`
- `select(i:long long):Option<K>`
- `range_count(lo:K,hi:K):long long`
- `keys():Vector<K>`
- `range_keys(lo:K,hi:K):Vector<K>`
- `cursor():BTreeKeyCursor<K>`
- `range_cursor(lo:K,hi:K) :BTreeKeyCursor<K>`
- `insert(key:K,value:V):Option<V>`
- `put(key:K,value:V):bool`
- `take(key:K):Option<V>`
- `erase(key:K):bool`
- `remove(key:K):bool`
- `pop_first():Option<BTreePair<K,V>>`
- `pop_last():Option<BTreePair<K,V>>`
- `split_off(key:K):BTreeMap<K,V>`
- `merge(other:BTreeMap<K,V>):long long`
- `append_checked(other:BTreeMap<K,V>) :Result<long long,BTreeMap<K,V>>`
- `clear():void`
- `validate():bool`
- `length():long long`
- `is_empty():bool`
- `height():long long`
- `insert(key:K):bool`
- `contains(key:K):bool`
- `remove(key:K):bool`
- `clear():void`
- `first():Option<K>`
- `last():Option<K>`
- `pop_first():Option<K>`
- `pop_last():Option<K>`
- `keys():Vector<K>`
- `range_keys(lo:K,hi:K):Vector<K>`
- `cursor():BTreeKeyCursor<K>`
- `range_cursor(lo:K,hi:K) :BTreeKeyCursor<K>`
- `rank(key:K):long long`
- `select(i:long long):Option<K>`
- `range_count(lo:K,hi:K):long long`
- `split_off(key:K):BTreeSet<K>`
- `union_with(other:BTreeSet<K>):long long`
- `intersect_with(other:BTreeSet<K>) :long long`
- `difference_with(other:BTreeSet<K>) :long long`
- `is_subset(other:BTreeSet<K>):bool`
- `validate():bool`
