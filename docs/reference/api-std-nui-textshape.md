# `std/nui/textshape.nx`

Import: `import "std/nui/textshape.nx";` (or the `std:` form where documented in STDLIB.md/NUI.md/WEB.md).

Declarations: 19 top-level, 0 methods.

- `function nui_utf8_decode` — `function nui_utf8_decode(text:string):Vector<int> {`
- `function nui_utf8_encode` — `function nui_utf8_encode(cp:int):String {`
- `function nui_is_mark` — `function nui_is_mark(cp:int):bool {`
- `function nui_is_rtl` — `function nui_is_rtl(cp:int):bool {`
- `function nui_is_digit` — `function nui_is_digit(cp:int):bool {`
- `function nui_lam_alef` — `function nui_lam_alef(alef:int,final:bool):int {`
- `function nui_arabic_shape` — `function nui_arabic_shape(text:string):String {`
- `function nui_bidi_visual` — `function nui_bidi_visual(text:string):String {`
- `function nui_has_rtl` — `function nui_has_rtl(text:string):bool {`
- `function nui_arabic_base` — `function nui_arabic_base(cp:int):int {`
- `function nui_is_regional` — `function nui_is_regional(cp:int):bool {`
- `function nui_is_combining` — `function nui_is_combining(cp:int):bool {`
- `function nui_cluster_next` — `function nui_cluster_next(text:string,pos:long long):long long {`
- `function nui_cluster_prev` — `function nui_cluster_prev(text:string,pos:long long):long long {`
- `function nui_cluster_count` — `function nui_cluster_count(text:string):long long {`
- `function nui_delete_cluster_before` — `function nui_delete_cluster_before(text:string, pos:long long):String {`
- `function nui_shape_cache_hits` — `function nui_shape_cache_hits():int {return nui_shape_hits;}`
- `function nui_shape_cache_misses` — `function nui_shape_cache_misses():int {return nui_shape_misses;}`
- `function nui_bidi_visual_cached` — `function nui_bidi_visual_cached(text:string):string {`
