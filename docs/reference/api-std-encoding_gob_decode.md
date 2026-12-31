# `std/encoding_gob_decode.nx`

Import: `import "std/encoding_gob_decode.nx";` (or the `std:` form where documented in STDLIB.md/NUI.md/WEB.md).

Declarations: 6 top-level, 4 methods.

- `function enc_gob_has_prefix` — `function enc_gob_has_prefix(text:String,prefix:string):bool {`
- `function enc_gob_split_top` — `function enc_gob_split_top(text:String,separator:unsigned char) :Vector<String> {`
- `function enc_gob_map_parts` — `function enc_gob_map_parts(key:String):Vector<String> {`
- `class GobDecoder` — `class GobDecoder {`
- `function enc_gob_key_text` — `function enc_gob_key_text(value:GobValue):String {`
- `function gob_decode` — `function gob_decode(data:String):Result<GobValue,int> {`

## Methods

- `feed(chunk:String):void`
- `finish():void`
- `input_offset():long long`
- `decode():Result<Option<GobValue>,int>`
