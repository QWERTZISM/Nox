# `std/soa.nx`

Import: `import "std/soa.nx";` (or the `std:` form where documented in STDLIB.md/NUI.md/WEB.md).

Declarations: 7 top-level, 62 methods.

- `class Column` — `class Column<T> {`
- `struct Soa2Row` — `struct Soa2Row<A,B> { a:A; b:B; }`
- `class Soa2` — `class Soa2<A,B> {`
- `struct Soa3Row` — `struct Soa3Row<A,B,C> { a:A; b:B; c:C; }`
- `class Soa3` — `class Soa3<A,B,C> {`
- `struct Soa4Row` — `struct Soa4Row<A,B,C,D> { a:A; b:B; c:C; d:D; }`
- `class Soa4` — `class Soa4<A,B,C,D> {`

## Methods

- `push(value:T):void`
- `length():long long`
- `is_empty():bool`
- `get(i:long long):T`
- `set(i:long long,value:T):void`
- `column():Vector<T>`
- `reserve(total:long long):void`
- `clear():void`
- `try_pop():Option<T>`
- `remove(i:long long):T`
- `swap_remove(i:long long):T`
- `push(a:A,b:B):void`
- `length():long long`
- `is_empty():bool`
- `get_a(i:long long):A`
- `get_b(i:long long):B`
- `set_a(i:long long,a:A):void`
- `set_b(i:long long,b:B):void`
- `column_a():Vector<A>`
- `column_b():Vector<B>`
- `reserve(total:long long):void`
- `clear():void`
- `try_pop():Option<Soa2Row<A,B>>`
- `remove(i:long long):Soa2Row<A,B>`
- `swap_remove(i:long long):Soa2Row<A,B>`
- `push(a:A,b:B,c:C):void`
- `length():long long`
- `is_empty():bool`
- `get_a(i:long long):A`
- `get_b(i:long long):B`
- `get_c(i:long long):C`
- `set_a(i:long long,a:A):void`
- `set_b(i:long long,b:B):void`
- `set_c(i:long long,c:C):void`
- `column_a():Vector<A>`
- `column_b():Vector<B>`
- `column_c():Vector<C>`
- `reserve(total:long long):void`
- `clear():void`
- `try_pop():Option<Soa3Row<A,B,C>>`
- `remove(i:long long):Soa3Row<A,B,C>`
- `swap_remove(i:long long):Soa3Row<A,B,C>`
- `push(a:A,b:B,c:C,d:D):void`
- `length():long long`
- `is_empty():bool`
- `get_a(i:long long):A`
- `get_b(i:long long):B`
- `get_c(i:long long):C`
- `get_d(i:long long):D`
- `set_a(i:long long,a:A):void`
- `set_b(i:long long,b:B):void`
- `set_c(i:long long,c:C):void`
- `set_d(i:long long,d:D):void`
- `column_a():Vector<A>`
- `column_b():Vector<B>`
- `column_c():Vector<C>`
- `column_d():Vector<D>`
- `reserve(total:long long):void`
- `clear():void`
- `try_pop():Option<Soa4Row<A,B,C,D>>`
- `remove(i:long long):Soa4Row<A,B,C,D>`
- `swap_remove(i:long long):Soa4Row<A,B,C,D>`
