# `std/trie.nx`

Import: `import "std/trie.nx";` (or the `std:` form where documented in STDLIB.md/NUI.md/WEB.md).

Declarations: 4 top-level, 19 methods.

- `class TrieValue` — `class TrieValue<V> {`
- `function triei_root_longs` — `function triei_root_longs(value:long long) :Vector<long long> {`
- `function triei_root_bools` — `function triei_root_bools(value:bool):Vector<bool> {`
- `class Trie` — `class Trie<V> {`

## Methods

- `peek():V`
- `take_value():V`
- `length():long long`
- `is_empty():bool`
- `node_count():long long`
- `insert(key:string,value:V):bool`
- `insert_owned(key:String,value:V) :bool`
- `contains(key:string):bool`
- `get(key:string):Option<V>`
- `get_or(key:string,fallback:V):V`
- `take(key:string):Option<V>`
- `remove(key:string):Option<V>`
- `clear():void`
- `prefix_count(prefix:string) :long long`
- `starts_with(prefix:string) :bool`
- `keys_with_prefix( prefix:string,limit:long long) :Vector<string>`
- `keys():Vector<string>`
- `longest_prefix_of(text:string) :Option<string>`
- `longest_prefix_value(text:string) :Option<V>`
