# `std/unicode_bidi.nx`

Import: `import "std/unicode_bidi.nx";` (or the `std:` form where documented in STDLIB.md/NUI.md/WEB.md).

Declarations: 17 top-level, 13 methods.

- `class BidiTable` — `class BidiTable {`
- `function unicode_bidi_class` — `function unicode_bidi_class(cp:long long):long long {`
- `function unicode_bidi_class_name` — `function unicode_bidi_class_name(cp:long long):String {`
- `function unicode_bidi_class_id_name` — `function unicode_bidi_class_id_name(cls:long long):String {`
- `class BidiEngine` — `class BidiEngine {`
- `function bidi_engine_for` — `function bidi_engine_for(data:String,base:long long) :Result<BidiEngine,long long> {`
- `function unicode_bidi_base_level` — `function unicode_bidi_base_level(data:String) :Result<long long,long long> {`
- `function unicode_bidi_levels` — `function unicode_bidi_levels(data:String,base:long long) :Result<Vector<long long>,long long> {`
- `function unicode_bidi_visual_order` — `function unicode_bidi_visual_order(data:String, base:long long) :Result<Vector<long long>,long long> {`
- `function unicode_bidi_reorder` — `function unicode_bidi_reorder(data:String,base:long long) :Result<String,long long> {`
- `function unicode_bidi_reorder_text` — `function unicode_bidi_reorder_text(text:string, base:long long):Result<string,long long> {`
- `function unicode_bidi_mirror_cp` — `function unicode_bidi_mirror_cp(cp:long long):long long {`
- `function unicode_bidi_is_mirrored` — `function unicode_bidi_is_mirrored(cp:long long):bool {`
- `function unicode_bidi_reorder_display` — `function unicode_bidi_reorder_display(data:String, base:long long):Result<String,long long> {`
- `function unicode_bidi_reorder_display_text` — `function unicode_bidi_reorder_display_text(text:string, base:long long):Result<string,long long> {`
- `function unicode_bidi_levels_for_classes` — `function unicode_bidi_levels_for_classes( classes:Vector<long long>,base:long long) :Result<Vector<long long>,long long> {`
- `function unicode_bidi_order_for_classes` — `function unicode_bidi_order_for_classes( classes:Vector<long long>,base:long long) :Result<Vector<long long>,long long> {`

## Methods

- `with_width(blob:string, width:long long):BidiTable`
- `class_of(cp:long long) :long long`
- `bracket_of(cp:long long) :long long`
- `mirror_of(cp:long long) :long long`
- `length():long long`
- `level_at(i:long long):long long`
- `auto_base():long long`
- `resolve(lo:long long,hi:long long, base:long long):void`
- `visual_order(lo:long long, hi:long long):Vector<long long>`
- `class_at(i:long long):long long`
- `cp_at(i:long long):long long`
- `resolve_all(base:long long):void`
- `visual_order_all() :Vector<long long>`
