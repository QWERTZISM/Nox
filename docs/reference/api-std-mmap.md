# `std/mmap.nx`

Import: `import "std/mmap.nx";` (or the `std:` form where documented in STDLIB.md/NUI.md/WEB.md).

Declarations: 5 top-level, 23 methods.

- `class MappedFile` — `class MappedFile {`
- `function mmap_open` — `function mmap_open(path:string):Result<MappedFile,int> {`
- `function mmap_open_write` — `function mmap_open_write(path:string) :Result<MappedFile,int> {`
- `function mmap_create_write` — `function mmap_create_write(path:string,size:long long) :Result<MappedFile,int> {`
- `function mmap_open_mode` — `function mmap_open_mode(path:string,mode:int, size:long long):Result<MappedFile,int> {`

## Methods

- `is_writable():bool`
- `length():long long`
- `is_empty():bool`
- `is_closed():bool`
- `byte_at(i:long long) :unsigned char`
- `slice(lo:long long,hi:long long) :String`
- `copy_all():String`
- `find_byte(needle:unsigned char, start:long long):long long`
- `view(lo:long long,hi:long long) :BorrowedView`
- `view_all():BorrowedView`
- `view_length(view:BorrowedView) :long long`
- `view_byte_at(view:BorrowedView, i:long long):unsigned char`
- `view_slice(view:BorrowedView, lo:long long,hi:long long):BorrowedView`
- `view_find_byte(view:BorrowedView, needle:unsigned char):long long`
- `view_equals_text(view:BorrowedView, text:string):bool`
- `view_slice_copy(view:BorrowedView) :String`
- `set_byte(i:long long,byte:unsigned char) :Result<long long,int>`
- `write_at(offset:long long,data:String) :Result<long long,int>`
- `write_text_at(offset:long long, text:string):Result<long long,int>`
- `fill(lo:long long,hi:long long, byte:unsigned char):Result<long long,int>`
- `sync():Result<long long,int>`
- `resize(new_len:long long) :Result<long long,int>`
- `close():Result<long long,int>`
