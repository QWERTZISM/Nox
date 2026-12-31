# `std/stream.nx`

Import: `import "std/stream.nx";` (or the `std:` form where documented in STDLIB.md/NUI.md/WEB.md).

Declarations: 11 top-level, 19 methods.

- `function stream_default_buffer` — `function stream_default_buffer():long long {return 65536;}`
- `function streami_check_cap` — `function streami_check_cap(cap:long long):bool {`
- `class FileReader` — `class FileReader {`
- `class FileWriter` — `class FileWriter {`
- `function stream_open_reader_buffered` — `function stream_open_reader_buffered(path:string, cap:long long):Result<FileReader,int> {`
- `function stream_open_reader` — `function stream_open_reader(path:string) :Result<FileReader,int> {`
- `function streami_open_writer` — `function streami_open_writer(path:string,cap:long long, append_mode:bool):Result<FileWriter,int> {`
- `function stream_open_writer_buffered` — `function stream_open_writer_buffered(path:string, cap:long long):Result<FileWriter,int> {`
- `function stream_open_writer` — `function stream_open_writer(path:string) :Result<FileWriter,int> {`
- `function stream_open_appender_buffered` — `function stream_open_appender_buffered(path:string, cap:long long):Result<FileWriter,int> {`
- `function stream_open_appender` — `function stream_open_appender(path:string) :Result<FileWriter,int> {`

## Methods

- `is_closed():bool`
- `is_eof():bool`
- `tell():long long`
- `read_chunk():Result<String,int>`
- `read(max:long long):Result<String,int>`
- `readline():Result<String,int>`
- `seek(offset:long long,whence:long long) :Result<long long,int>`
- `size():Result<long long,int>`
- `close():Result<long long,int>`
- `is_closed():bool`
- `tell():long long`
- `flush():Result<long long,int>`
- `write(data:String) :Result<long long,int>`
- `write_text(text:string) :Result<long long,int>`
- `sync():Result<long long,int>`
- `seek(offset:long long,whence:long long) :Result<long long,int>`
- `size():Result<long long,int>`
- `truncate(size:long long) :Result<long long,int>`
- `close():Result<long long,int>`
