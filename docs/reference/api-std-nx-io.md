# `std/nx/io.nx`

Import: `import "std/nx/io.nx";` (or the `std:` form where documented in STDLIB.md/NUI.md/WEB.md).

Declarations: 5 top-level, 11 methods.

- `class PyBytesIO` — `class PyBytesIO {`
- `function io_open_read_text` — `function io_open_read_text(path:string):Result<String,int> {`
- `function io_open_read_bytes` — `function io_open_read_bytes(path:string,limit:long long):Result<String,int> {`
- `function io_open_write_text` — `function io_open_write_text(path:string,text:string):Result<long long,int> {`
- `function io_open_write_bytes` — `function io_open_write_bytes(path:string,data:String):Result<long long,int> {`

## Methods

- `from_bytes(data:String):PyBytesIO`
- `length():long long`
- `tell():long long`
- `is_closed():bool`
- `close():void`
- `write(data:String):Result<long long,int>`
- `read(count:long long):Result<String,int>`
- `readline():Result<String,int>`
- `seek(offset:long long,whence:long long):Result<long long,int>`
- `getvalue():String`
- `truncate(size:long long):Result<long long,int>`
