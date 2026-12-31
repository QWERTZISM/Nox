# `std/image_codecs.nx`

Import: `import "std/image_codecs.nx";` (or the `std:` form where documented in STDLIB.md/NUI.md/WEB.md).

Declarations: 21 top-level, 0 methods.

- `class RgbaImage` — `class RgbaImage { public let width:long long; public let height:long long; public let pixels:String;`
- `class IciReader` — `class IciReader { private let d:String; public constructor(d:String) {self.d=move d;}`
- `function append_owned` — `public function append_owned(x:String):void { self.s.append_owned(move x); }`
- `function take` — `public function take():String {return self.s.take();} }`
- `function ici_check_dims` — `function ici_check_dims(w:long long,h:long long):long long { if w<1 || h<1 {return 1;}`
- `function ici_clamp` — `function ici_clamp(v:long long):long long { if v<0 {return 0;} if v>255 {return 255;} return v; }`
- `function ici_gif_lzw` — `function ici_gif_lzw(comp:String,min_code:long long, expected:long long):Result<String,int> {`
- `function gif_decode` — `function gif_decode(raw:String):Result<RgbaImage,int> { let data=IciReader(move raw); let n=data.length();`
- `function gif_frame_count` — `function gif_frame_count(raw:String):Result<long long,int> { let data=IciReader(move raw); let n=data.length();`
- `function ici_gif_lzw_encode` — `function ici_gif_lzw_encode(indices:String,min_code:long long) :String { let clear=1<<min_code; let eoi=clear+1;`
- `function bmp_decode` — `function bmp_decode(raw:String):Result<RgbaImage,int> { let data=IciReader(move raw); let n=data.length();`
- `function bmp_encode_rgba` — `function bmp_encode_rgba(width:long long,height:long long, rgba:String,bpp:long long):Result<String,int> {`
- `class JpegInfo` — `class JpegInfo { public let width:long long; public let height:long long; public let components:long long;`
- `function ici_vec_fill` — `function ici_vec_fill(n:long long,v:long long) :Vector<long long> { let out=Vector<long long>();`
- `function ici_jpeg_cos` — `function ici_jpeg_cos(k:long long):double { let t=[1.0,0.9807852804032304,0.9238795325112867,`
- `function decode` — `public function decode():Result<RgbaImage,int> { let info_r=self.parse_headers(); if info_r.is_err() {`
- `function jpeg_info` — `function jpeg_info(raw:String):Result<JpegInfo,int> { let j=IciJpeg(move raw); return j.parse_headers(); }`
- `function jpeg_decode` — `function jpeg_decode(raw:String):Result<RgbaImage,int> { let j=IciJpeg(move raw); return j.decode(); }`
- `class WebpInfo` — `class WebpInfo { public let width:long long; public let height:long long;`
- `function webp_info` — `function webp_info(raw:String):Result<WebpInfo,int> { let data=IciReader(move raw); let n=data.length();`
- `function webp_decode` — `function webp_decode(raw:String):Result<RgbaImage,int> { let info_r=webp_info(move raw); if info_r.is_err() {`
