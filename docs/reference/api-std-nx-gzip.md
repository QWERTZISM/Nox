# `std/nx/gzip.nx`

Import: `import "std/nx/gzip.nx";` (or the `std:` form where documented in STDLIB.md/NUI.md/WEB.md).

Declarations: 6 top-level, 0 methods.

- `function gzip_compress` — `function gzip_compress(data:String,level:long long, mtime:long long):Result<String,int> {`
- `function gzip_decompress` — `function gzip_decompress(data:String):Result<String,int> {`
- `function gzip_decompress_capped` — `function gzip_decompress_capped(data:String, max_out:long long):Result<String,int> {`
- `function pyi2_gzip_member` — `function pyi2_gzip_member(data:String,deflate_start:long long, member_end:long long, max_out:long long):Result<String,int> {`
- `function gzip_open_read` — `function gzip_open_read(path:string):Result<String,int> {`
- `function gzip_open_write` — `function gzip_open_write(path:string,data:String, level:long long):Result<long long,int> {`
