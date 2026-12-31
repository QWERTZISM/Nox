# `std/nx/png.nx`

Import: `import "std/nx/png.nx";` (or the `std:` form where documented in STDLIB.md/NUI.md/WEB.md).

Declarations: 21 top-level, 13 methods.

- `class PngImage` — `class PngImage {`
- `function pyi_png_be32` — `function pyi_png_be32(data:String,off:long long):long long {`
- `function pyi_png_type_is` — `function pyi_png_type_is(data:String,off:long long, a:long long,b:long long,c:long long,d:long long):bool {`
- `function pyi_png_channels` — `function pyi_png_channels(color_type:long long):long long {`
- `function pyi_png_depth_ok` — `function pyi_png_depth_ok(color_type:long long, depth:long long):bool {`
- `function pyi_png_paeth` — `function pyi_png_paeth(a:long long,b:long long,c:long long) :long long {`
- `function pyi_png_to8` — `function pyi_png_to8(sample:long long,depth:long long):long long {`
- `class PyiPngExpanded` — `class PyiPngExpanded {`
- `class PyiPngParsed` — `class PyiPngParsed {`
- `function pyi_png_parse` — `function pyi_png_parse(data:String,max_pixels:long long) :Result<PyiPngParsed,int> {`
- `function png_decode_capped` — `function png_decode_capped(data:String,max_pixels:long long) :Result<PngImage,int> {`
- `function pyi_png_pass_start` — `function pyi_png_pass_start(pass:long long,is_x:bool):long long {`
- `function pyi_png_pass_step` — `function pyi_png_pass_step(pass:long long,is_x:bool):long long {`
- `function pyi_png_pass_dim` — `function pyi_png_pass_dim(size:long long,pass:long long, interlace:long long,is_x:bool):long long {`
- `function pyi_png_pass_pos` — `function pyi_png_pass_pos(index:long long,pass:long long, interlace:long long,is_x:bool):long long {`
- `function png_decode` — `function png_decode(data:String):Result<PngImage,int> {`
- `class PngRowReader` — `class PngRowReader {`
- `function png_open_rows_capped` — `function png_open_rows_capped(data:String,max_pixels:long long) :Result<PngRowReader,int> {`
- `function png_open_rows` — `function png_open_rows(data:String):Result<PngRowReader,int> {`
- `function pyi_png_chunk` — `function pyi_png_chunk(out:String,kind:String,data:String):String {`
- `function png_encode_rgba` — `function png_encode_rgba(width:long long,height:long long, rgba:String):Result<String,int> {`

## Methods

- `take_row():String`
- `take_cur():String`
- `close_inflate():void`
- `drop_data():void`
- `pull_exact(n:long long) :Result<String,int>`
- `finish_inflate():Result<long long,int>`
- `unfilter_row(filtered:String, rowbytes:long long,bpp:long long,prev:String) :Result<String,int>`
- `expand_row(cur:String,pw:long long) :Result<PyiPngExpanded,int>`
- `decode_inner():Result<PngImage,int>`
- `decode():Result<PngImage,int>`
- `is_buffered():bool`
- `rows_remaining():long long`
- `next_row():Result<Option<String>,int>`
