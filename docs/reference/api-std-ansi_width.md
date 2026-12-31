# `std/ansi_width.nx`

Import: `import "std/ansi_width.nx";` (or the `std:` form where documented in STDLIB.md/NUI.md/WEB.md).

Declarations: 10 top-level, 0 methods.

- `function ansi_is_combining` — `function ansi_is_combining(cp:long long):bool {`
- `function ansi_is_wide` — `function ansi_is_wide(cp:long long):bool {`
- `function ansi_char_width` — `function ansi_char_width(cp:long long):long long {`
- `function ansi_width` — `function ansi_width(text:String):long long {`
- `function ansi_width_text` — `function ansi_width_text(text:string):long long {`
- `function ansi_width_strict` — `function ansi_width_strict(text:String) :Result<long long,int> {`
- `function ansi_truncate` — `function ansi_truncate(text:String,max_width:long long) :String {`
- `function ansi_pad_right` — `function ansi_pad_right(text:String,width:long long) :String {`
- `function ansi_pad_left` — `function ansi_pad_left(text:String,width:long long) :String {`
- `function ansi_pad_center` — `function ansi_pad_center(text:String,width:long long) :String {`
