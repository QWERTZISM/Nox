# `std/nx/lzma.nx`

Import: `import "std/nx/lzma.nx";` (or the `std:` form where documented in STDLIB.md/NUI.md/WEB.md).

Declarations: 7 top-level, 0 methods.

- `function lzma_FORMAT_XZ` — `function lzma_FORMAT_XZ():long long {return 1;}`
- `function lzma_CHECK_CRC64` — `function lzma_CHECK_CRC64():long long {return 4;}`
- `function lzma_PRESET_DEFAULT` — `function lzma_PRESET_DEFAULT():long long {return 6;}`
- `function lzma_compress` — `function lzma_compress(data:String):Result<String,int> {`
- `function lzma_compress_preset` — `function lzma_compress_preset(data:String,preset:long long):Result<String,int> {`
- `function lzma_decompress` — `function lzma_decompress(data:String):Result<String,int> {`
- `function lzma_decompress_capped` — `function lzma_decompress_capped(data:String,max_out:long long):Result<String,int> {`
