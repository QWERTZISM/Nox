# `std/nx/zlib.nx`

Import: `import "std/nx/zlib.nx";` (or the `std:` form where documented in STDLIB.md/NUI.md/WEB.md).

Declarations: 20 top-level, 9 methods.

- `function zlib_Z_BEST_COMPRESSION` — `function zlib_Z_BEST_COMPRESSION():long long {return 9;}`
- `function zlib_Z_BEST_SPEED` — `function zlib_Z_BEST_SPEED():long long {return 1;}`
- `function zlib_Z_DEFAULT_COMPRESSION` — `function zlib_Z_DEFAULT_COMPRESSION():long long {return -1;}`
- `function pyi2_zlib_compress_wbits` — `function pyi2_zlib_compress_wbits(data:String,level:long long,wbits:long long):Result<String,int> {`
- `function pyi2_zlib_decompress_wbits` — `function pyi2_zlib_decompress_wbits(data:String,wbits:long long,max_out:long long):Result<String,int> {`
- `function zlib_compress` — `function zlib_compress(data:String):Result<String,int> {`
- `function zlib_compress_level` — `function zlib_compress_level(data:String,level:long long):Result<String,int> {`
- `function zlib_decompress` — `function zlib_decompress(data:String):Result<String,int> {`
- `function zlib_decompress_capped` — `function zlib_decompress_capped(data:String,max_out:long long):Result<String,int> {`
- `function zlib_raw_deflate` — `function zlib_raw_deflate(data:String,level:long long):Result<String,int> {`
- `function zlib_raw_inflate` — `function zlib_raw_inflate(data:String,max_out:long long):Result<String,int> {`
- `function zlib_crc32` — `function zlib_crc32(data:String):unsigned long long {`
- `function zlib_crc32_value` — `function zlib_crc32_value(data:String,value:unsigned long long):unsigned long long {`
- `function zlib_adler32` — `function zlib_adler32(data:String):unsigned long long {`
- `class ZlibInflateStream` — `class ZlibInflateStream {`
- `function pyi2_inflate_open` — `function pyi2_inflate_open(wbits:long long,max_out:long long) :Result<ZlibInflateStream,int> {`
- `function zlib_inflate_open_capped` — `function zlib_inflate_open_capped(max_out:long long) :Result<ZlibInflateStream,int> {`
- `function zlib_inflate_open` — `function zlib_inflate_open():Result<ZlibInflateStream,int> {`
- `function zlib_raw_inflate_open_capped` — `function zlib_raw_inflate_open_capped(max_out:long long) :Result<ZlibInflateStream,int> {`
- `function zlib_deflate_open` — `function zlib_deflate_open(level:long long) :Result<DeflateStream,int> { let chosen=level; if chosen==-1 {chosen=6;}`

## Methods

- `is_ended():bool`
- `is_closed():bool`
- `output_pending():bool`
- `total_out():long long`
- `unused_input():long long`
- `close():void`
- `feed(chunk:String):Result<String,int>`
- `drain():Result<String,int>`
- `finish():Result<long long,int>`
