# `std/compress.nx`

Import: `import "std/compress.nx";` (or the `std:` form where documented in STDLIB.md/NUI.md/WEB.md).

Declarations: 23 top-level, 6 methods.

- `function compressi_seam_result` — `function compressi_seam_result(n:int):Result<String,int> {`
- `function brotli_available` — `function brotli_available():bool {`
- `function brotli_compress` — `function brotli_compress(data:String,quality:long long) :Result<String,int> {`
- `function brotli_decompress_capped` — `function brotli_decompress_capped(data:String, max_out:long long):Result<String,int> {`
- `function brotli_decompress` — `function brotli_decompress(data:String) :Result<String,int> {`
- `function zstd_available` — `function zstd_available():bool {`
- `function zstd_compress` — `function zstd_compress(data:String,level:long long) :Result<String,int> {`
- `function zstd_decompress_capped` — `function zstd_decompress_capped(data:String, max_out:long long):Result<String,int> {`
- `function zstd_decompress` — `function zstd_decompress(data:String) :Result<String,int> {`
- `class Lz4Encoder` — `class Lz4Encoder {`
- `function lz4_block_compress` — `function lz4_block_compress(data:String):String {`
- `function lz4_block_bound` — `function lz4_block_bound(n:long long):long long {`
- `class Lz4Decoder` — `class Lz4Decoder {`
- `function lz4_block_decompress` — `function lz4_block_decompress(data:String,max_out:long long) :Result<String,int> {`
- `function lz4_block_decompress_exact` — `function lz4_block_decompress_exact(data:String, expected:long long):Result<String,int> {`
- `function lz4_frame_compress` — `function lz4_frame_compress(data:String):String {`
- `function lz4i_u32le` — `function lz4i_u32le(data:String,at:long long) :unsigned long long {`
- `function lz4_frame_decompress` — `function lz4_frame_decompress(data:String,max_out:long long) :Result<String,int> {`
- `function compress_algorithms` — `function compress_algorithms():String {`
- `function compress_unavailable` — `function compress_unavailable():String {`
- `function compress_available` — `function compress_available(name:string):bool {`
- `function compress_compress` — `function compress_compress(name:string,data:String, level:long long):Result<String,int> {`
- `function compress_decompress` — `function compress_decompress(name:string,data:String, max_out:long long):Result<String,int> {`

## Methods

- `encode_block():String`
- `output_length():long long`
- `output_from(start:long long):String`
- `take_output():String`
- `append_raw(start:long long, length:long long):Result<long long,int>`
- `decode_block(start:long long, length:long long):Result<long long,int>`
