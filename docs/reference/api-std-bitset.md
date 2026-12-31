# `std/bitset.nx`

Import: `import "std/bitset.nx";` (or the `std:` form where documented in STDLIB.md/NUI.md/WEB.md).

Declarations: 10 top-level, 48 methods.

- `function bitset_max_bits` — `function bitset_max_bits():long long {`
- `function bits_popcount64` — `function bits_popcount64(x:unsigned long long):long long {`
- `function bits_count_trailing_zeros64` — `function bits_count_trailing_zeros64( x:unsigned long long):long long {`
- `function bits_count_leading_zeros64` — `function bits_count_leading_zeros64( x:unsigned long long):long long {`
- `function bits_rotate_left64` — `function bits_rotate_left64(x:unsigned long long, count:long long):unsigned long long {`
- `function bits_rotate_right64` — `function bits_rotate_right64(x:unsigned long long, count:long long):unsigned long long {`
- `function bits_reverse64` — `function bits_reverse64(x:unsigned long long ):unsigned long long {`
- `function bits_lowest_set64` — `function bits_lowest_set64(x:unsigned long long):long long {`
- `function bits_highest_set64` — `function bits_highest_set64(x:unsigned long long):long long {`
- `class BitSet` — `class BitSet {`

## Methods

- `with_length( length:long long):Result<BitSet,int>`
- `filled(length:long long, value:bool):Result<BitSet,int>`
- `from_words( words:Vector<unsigned long long>, length:long long):Result<BitSet,int>`
- `from_indices( indices:Vector<long long>):Result<BitSet,int>`
- `length():long long`
- `is_empty():bool`
- `word_count():long long`
- `capacity_bits():long long`
- `grow(length:long long ):Result<long long,int>`
- `resize(length:long long ):Result<long long,int>`
- `shrink_to_fit():void`
- `clear():void`
- `clear_all():void`
- `clone():BitSet`
- `word_at(i:long long ):Option<unsigned long long>`
- `to_words( ):Vector<unsigned long long>`
- `test(i:long long ):Result<bool,int>`
- `set(i:long long):Result<bool,int>`
- `clear_bit(i:long long ):Result<bool,int>`
- `clear(i:long long):Result<bool,int>`
- `flip(i:long long):Result<bool,int>`
- `set_range(lo:long long,hi:long long ):Result<long long,int>`
- `clear_range(lo:long long,hi:long long ):Result<long long,int>`
- `flip_range(lo:long long,hi:long long ):Result<long long,int>`
- `count():long long`
- `count_range(lo:long long, hi:long long):Result<long long,int>`
- `any():bool`
- `none_set():bool`
- `all():bool`
- `first_set():Option<long long>`
- `last_set():Option<long long>`
- `next_set(from:long long ):Option<long long>`
- `set_bits():Vector<long long>`
- `complement():BitSet`
- `union(other:BitSet):BitSet`
- `intersection(other:BitSet):BitSet`
- `difference(other:BitSet):BitSet`
- `symmetric_difference( other:BitSet):BitSet`
- `union_with(other:BitSet):void`
- `intersection_with(other:BitSet):void`
- `difference_with(other:BitSet):void`
- `symmetric_difference_with( other:BitSet):void`
- `is_subset(other:BitSet):bool`
- `is_superset(other:BitSet):bool`
- `is_disjoint(other:BitSet):bool`
- `equals(other:BitSet):bool`
- `shift_left(n:long long ):Result<BitSet,int>`
- `shift_right(n:long long ):Result<BitSet,int>`
