# `std/vector.nx`

Import: `import "std/vector.nx";` (or the `std:` form where documented in STDLIB.md/NUI.md/WEB.md).

Declarations: 3 top-level, 34 methods.

- `struct IndexIterator` — `struct IndexIterator {`
- `struct BorrowedView` — `struct BorrowedView {`
- `class Vector` — `class Vector<T> {`

## Methods

- `length():long long`
- `capacity():long long`
- `is_empty():bool`
- `indices():IndexIterator`
- `at(i:long long):T`
- `get(i:long long):Option<T>`
- `set(i:long long,value:T):void`
- `push(value:T):void`
- `reserve(total:long long):void`
- `pop():T`
- `try_pop():Option<T>`
- `swap_remove(i:long long):T`
- `remove(i:long long):T`
- `reverse():void`
- `clear():void`
- `fill(value:T,count:long long):void`
- `resize(n:long long,value:T):void`
- `fill_range(lo:long long,hi:long long, value:T):void`
- `clone():Vector<T>`
- `append(value:T):void`
- `extend(other:Vector<T>):void`
- `insert(index:long long,value:T):void`
- `pop(index:long long):T`
- `copy():Vector<T>`
- `view(lo:long long,hi:long long) :BorrowedView`
- `view_all():BorrowedView`
- `view_length(view:BorrowedView) :long long`
- `at(view:BorrowedView,i:long long):T`
- `get(view:BorrowedView,i:long long) :Option<T>`
- `view_slice(view:BorrowedView, lo:long long,hi:long long):BorrowedView`
- `view_indices(view:BorrowedView) :IndexIterator`
- `clone(view:BorrowedView) :Vector<T>`
- `view_set(view:BorrowedView,i:long long, value:T):void`
- `view_reverse(view:BorrowedView):void`
