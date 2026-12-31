# `std/tui_text.nx`

Import: `import "std/tui_text.nx";` (or the `std:` form where documented in STDLIB.md/NUI.md/WEB.md).

Declarations: 8 top-level, 0 methods.

- `function tui_cp_count` — `function tui_cp_count(text:String):long long {`
- `function tui_wrap_lines` — `function tui_wrap_lines(text:String,width:long long) :Vector<String> {`
- `function tui_wrap_paragraph` — `function tui_wrap_paragraph(text:String, width:long long):Vector<String> {`
- `function tui_cp_width_prefix` — `function tui_cp_width_prefix(text:String, count:long long):long long {`
- `function tui_slice_width` — `function tui_slice_width(text:String,offset:long long, width:long long):String {`
- `function tui_insert_cp` — `function tui_insert_cp(text:String,index:long long, cp:long long):String {`
- `function tui_delete_cp` — `function tui_delete_cp(text:String,index:long long) :String {`
- `function tui_slice_cp` — `function tui_slice_cp(text:String,lo:long long, hi:long long):String {`
