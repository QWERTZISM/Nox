# `std/slice.nx`

Import: `import "std/slice.nx";` (or the `std:` form where documented in STDLIB.md/NUI.md/WEB.md).

Declarations: 6 top-level, 46 methods.

- `function slice_max_length` — `function slice_max_length():long long {`
- `class SlicePair` — `class SlicePair<T> {`
- `class Slice` — `class Slice<T> {`
- `function slice_of` — `function slice_of<T>(items:Vector<T>,lo:long long, hi:long long):Result<Slice<T>,int> {`
- `function slice_from_view` — `function slice_from_view<T>(owner:Vector<T>, view:BorrowedView):Slice<T> {`
- `function slice_concat` — `function slice_concat<T>(left:Slice<T>,right:Slice<T>) :Slice<T> {`

## Methods

- `empty():Slice<T>`
- `from_vector( items:Vector<T>):Slice<T>`
- `from_range(items:Vector<T>, lo:long long,hi:long long) :Result<Slice<T>,int>`
- `repeat(value:T,count:long long) :Result<Slice<T>,int>`
- `length():long long`
- `is_empty():bool`
- `indices():IndexIterator`
- `at(i:long long):T`
- `get(i:long long):Option<T>`
- `first():Option<T>`
- `last():Option<T>`
- `set(i:long long,value:T):void`
- `try_set(i:long long,value:T) :Result<long long,int>`
- `swap(i:long long,j:long long) :Result<long long,int>`
- `fill(value:T):void`
- `clone():Slice<T>`
- `to_vector():Vector<T>`
- `take_vector():Vector<T>`
- `try_sub_slice(lo:long long, hi:long long):Result<Slice<T>,int>`
- `sub_slice(lo:long long, hi:long long):Slice<T>`
- `prefix(count:long long) :Result<Slice<T>,int>`
- `suffix(count:long long) :Result<Slice<T>,int>`
- `split_at(mid:long long) :Result<SlicePair<T>,int>`
- `chunks(size:long long) :Result<Vector<Slice<T>>,int>`
- `rchunks(size:long long) :Result<Vector<Slice<T>>,int>`
- `windows(size:long long) :Result<Vector<Slice<T>>,int>`
- `reverse_in_place():void`
- `reversed():Slice<T>`
- `rotate_left(k:long long) :Result<long long,int>`
- `rotate_right(k:long long) :Result<long long,int>`
- `contains(value:T):bool`
- `index_of(value:T):long long`
- `rindex_of(value:T):long long`
- `count_of(value:T):long long`
- `min():Option<T>`
- `max():Option<T>`
- `equals(other:Slice<T>):bool`
- `compare(other:Slice<T>) :long long`
- `starts_with(other:Slice<T>) :bool`
- `ends_with(other:Slice<T>) :bool`
- `map<U,F>(f:F):Slice<U>`
- `filter<F>(pred:F):Slice<T>`
- `any<F>(pred:F):bool`
- `all<F>(pred:F):bool`
- `find_position<F>(pred:F) :long long`
- `fold<A,F>(init:A,f:F):A`
