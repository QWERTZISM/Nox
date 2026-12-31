# `std/nui/render.nx`

Import: `import "std/nui/render.nx";` (or the `std:` form where documented in STDLIB.md/NUI.md/WEB.md).

Declarations: 19 top-level, 26 methods.

- `function nui_i64` — `function nui_i64(x:int):long long {return (long long)x;}`
- `function nui_floor` — `function nui_floor(x:double):int {`
- `function nui_ceil` — `function nui_ceil(x:double):int {`
- `function nui_clamp_d` — `function nui_clamp_d(x:double,lo:double,hi:double):double {`
- `function nui_abs_d` — `function nui_abs_d(x:double):double {if x<0.0 {return -x;} return x;}`
- `function nui_min_i` — `function nui_min_i(a:int,b:int):int {if a<b {return a;} return b;}`
- `function nui_max_i` — `function nui_max_i(a:int,b:int):int {if a>b {return a;} return b;}`
- `function nui_make_pixels` — `function nui_make_pixels(w:int,h:int):Vector<int> {`
- `struct NuiClip` — `struct NuiClip {`
- `class NuiCanvas` — `class NuiCanvas {`
- `function nui_sqrt` — `function nui_sqrt(x:double):double {`
- `function nui_number_string` — `function nui_number_string(v:long long):String {`
- `function nui_adler32` — `function nui_adler32(data:Vector<unsigned char>):long long {`
- `function nui_crc32_byte` — `function nui_crc32_byte(crc:long long,b:int):long long {`
- `function nui_png_signature` — `function nui_png_signature():Vector<unsigned char> {`
- `function nui_png_ihdr` — `function nui_png_ihdr(w:int,h:int):Vector<unsigned char> {`
- `function nui_png_chunk` — `function nui_png_chunk(out:Vector<unsigned char>,kind:string,data:Vector<unsigned char>):Vector<unsigned char> {`
- `function nui_pixel_diff_count` — `function nui_pixel_diff_count(a:Vector<int>, b:Vector<int>):long long {`
- `function nui_pixel_diff_max` — `function nui_pixel_diff_max(a:Vector<int>, b:Vector<int>):int {`

## Methods

- `resize(w:int,h:int):void`
- `push_clip(x:int,y:int,w:int,h:int):void`
- `pop_clip():void`
- `clip_depth():long long`
- `blend_pixel(x:int,y:int,color:int):void`
- `pixel_at(x:int,y:int):int`
- `clear(color:int):void`
- `fill_rect(x:int,y:int,w:int,h:int,color:int):void`
- `fill_rounded(x:double,y:double,w:double,h:double,radius:double,color:int):void`
- `border_rounded(x:double,y:double,w:double,h:double,radius:double,thickness:double,color:int):void`
- `shadow_rounded(x:double,y:double,w:double,h:double,radius:double,color:int):void`
- `fill_circle(cx:double,cy:double,radius:double,color:int):void`
- `ring_circle(cx:double,cy:double,radius:double,thickness:double,color:int):void`
- `line(x0:double,y0:double,x1:double,y1:double,thickness:double,color:int):void`
- `blit(src:Vector<int>,iw:int,ih:int,x:int,y:int):void`
- `has_ext_glyph(code:int):bool`
- `has_emoji(code:int):bool`
- `missing_glyph_count(text:string):int`
- `truncate_ellipsis(text:string, size:double,max_width:double):String`
- `text_width(text:string,size:double):double`
- `line_height(size:double):double`
- `draw_text(x:double,y:double,text:string,size:double,color:int):double`
- `draw_emoji_at(code:int,x:double,y:double, size:double):bool`
- `hash_pixels():long long`
- `save_ppm(path:string):bool`
- `save_png(path:string):bool`
