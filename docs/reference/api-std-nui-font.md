# `std/nui/font.nx`

Import: `import "std/nui/font.nx";` (or the `std:` form where documented in STDLIB.md/NUI.md/WEB.md).

Declarations: 8 top-level, 0 methods.

- `struct NuiGlyph` — `struct NuiGlyph {`
- `function nui_font_glyphs` — `function nui_font_glyphs():Vector<NuiGlyph> {`
- `function nui_hex_value` — `function nui_hex_value(b:int):int {`
- `function nui_glyph_alpha` — `function nui_glyph_alpha(g:NuiGlyph,x:int,y:int):int {`
- `function nui_utf8_len` — `function nui_utf8_len(text:string,i:long long,n:long long):long long {`
- `function nui_utf8_code` — `function nui_utf8_code(text:string,i:long long,n:long long):int {`
- `function nui_glyph_index` — `function nui_glyph_index(code:int):int {`
- `function nui_font_alpha_table` — `function nui_font_alpha_table():Vector<int> {`
