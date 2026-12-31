# `std/fast_hash.nx`

Import: `import "std/fast_hash.nx";` (or the `std:` form where documented in STDLIB.md/NUI.md/WEB.md).

Declarations: 14 top-level, 6 methods.

- `function fhi_rotl64` — `function fhi_rotl64(x:unsigned long long,r:unsigned long long) :unsigned long long {`
- `function fhi_rotl32` — `function fhi_rotl32(x:unsigned long long,r:unsigned long long) :unsigned long long {`
- `function fhi_xxh64_round` — `function fhi_xxh64_round(acc:unsigned long long, lane:unsigned long long):unsigned long long {`
- `function fhi_xxh64_merge` — `function fhi_xxh64_merge(acc:unsigned long long, lane:unsigned long long):unsigned long long {`
- `function fast_hash_xxh64` — `function fast_hash_xxh64(data:String,seed:unsigned long long) :unsigned long long {`
- `function fhi_xxh32_round` — `function fhi_xxh32_round(acc:unsigned long long, lane:unsigned long long):unsigned long long {`
- `function fast_hash_xxh32` — `function fast_hash_xxh32(data:String,seed:unsigned long long) :unsigned long long {`
- `function fast_hash_fnv1a64` — `function fast_hash_fnv1a64(data:String):unsigned long long {`
- `function fast_hash_xxh64_hex` — `function fast_hash_xxh64_hex(data:String, seed:unsigned long long):String {`
- `function suffix_array` — `function suffix_array(data:String):Vector<long long> {`
- `function suffix_lcp` — `function suffix_lcp(data:String,sa:Vector<long long>) :Vector<long long> {`
- `class SuffixIndex` — `class SuffixIndex {`
- `function suffix_search` — `function suffix_search(data:String,needle:String) :Vector<long long> {`
- `function suffix_count` — `function suffix_count(data:String,needle:String):long long {`

## Methods

- `length():long long`
- `suffix_at(i:long long):long long`
- `array_clone():Vector<long long>`
- `lcp():Vector<long long>`
- `search(needle:String):Vector<long long>`
- `count(needle:String):long long`
