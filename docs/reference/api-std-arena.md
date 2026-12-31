# `std/arena.nx`

Import: `import "std/arena.nx";` (or the `std:` form where documented in STDLIB.md/NUI.md/WEB.md).

Declarations: 2 top-level, 24 methods.

- `struct ArenaMark` — `struct ArenaMark {`
- `class TempArena` — `class TempArena {`

## Methods

- `with_capacity(capacity:long long) :TempArena`
- `length():long long`
- `capacity():long long`
- `is_empty():bool`
- `reserve(total:long long):void`
- `checkpoint():ArenaMark`
- `rewind(mark:ArenaMark):void`
- `reset():void`
- `append(text:string):void`
- `append_byte(b:unsigned char):void`
- `append_owned(other:String):void`
- `append_i64(value:long long):void`
- `append_repeat(text:string, count:long long):void`
- `view(lo:long long,hi:long long) :BorrowedView`
- `view_all():BorrowedView`
- `view_since(mark:ArenaMark) :BorrowedView`
- `view_length(view:BorrowedView) :long long`
- `view_byte_at(view:BorrowedView, i:long long):unsigned char`
- `view_slice(view:BorrowedView, lo:long long,hi:long long):BorrowedView`
- `view_equals_text(view:BorrowedView, text:string):bool`
- `view_hash(view:BorrowedView) :long long`
- `view_find_byte(view:BorrowedView, needle:unsigned char):long long`
- `materialize(view:BorrowedView) :String`
- `view_to_string(view:BorrowedView) :string`
