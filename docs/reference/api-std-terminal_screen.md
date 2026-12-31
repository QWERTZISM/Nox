# `std/terminal_screen.nx`

Import: `import "std/terminal_screen.nx";` (or the `std:` form where documented in STDLIB.md/NUI.md/WEB.md).

Declarations: 7 top-level, 33 methods.

- `class TermCell` — `class TermCell {`
- `function term_cell_blank` — `function term_cell_blank():TermCell {`
- `function term_cell_styled_blank` — `function term_cell_styled_blank(style:AnsiStyle) :TermCell {`
- `function term_cell_char` — `function term_cell_char(cp:long long,style:AnsiStyle) :TermCell {`
- `class ScreenBuffer` — `class ScreenBuffer {`
- `function termi_size_valid` — `function termi_size_valid(w:long long,h:long long) :bool {`
- `function term_screen_new` — `function term_screen_new(w:long long,h:long long) :Result<ScreenBuffer,int> {`

## Methods

- `clone():TermCell`
- `is_blank():bool`
- `is_continuation():bool`
- `is_default_blank():bool`
- `equals(other:TermCell):bool`
- `style():AnsiStyle`
- `width():long long`
- `init_cells():void`
- `width():long long`
- `height():long long`
- `cursor_x():long long`
- `cursor_y():long long`
- `set_cursor(x:long long, y:long long):void`
- `clone():ScreenBuffer`
- `copy_from(other:ScreenBuffer) :void`
- `in_bounds(x:long long, y:long long):bool`
- `cell_at(x:long long, y:long long):Option<TermCell>`
- `set_cell(x:long long,y:long long, cell:TermCell):bool`
- `clear():void`
- `clear_with(style:AnsiStyle):void`
- `fill_rect(x:long long,y:long long, rect_w:long long,rect_h:long long, cell:TermCell):void`
- `write_text_at(x:long long, y:long long,text:String,style:AnsiStyle) :long long`
- `line_text(y:long long) :String`
- `scroll_up_region(top:long long, bottom:long long,n:long long, style:AnsiStyle):void`
- `scroll_down_region(top:long long, bottom:long long,n:long long, style:AnsiStyle):void`
- `insert_lines_at(y:long long, top:long long,bottom:long long, n:long long,style:AnsiStyle):void`
- `delete_lines_at(y:long long, top:long long,bottom:long long, n:long long,style:AnsiStyle):void`
- `insert_chars_at(x:long long, y:long long,n:long long, style:AnsiStyle):void`
- `delete_chars_at(x:long long, y:long long,n:long long, style:AnsiStyle):void`
- `erase_chars_at(x:long long, y:long long,n:long long, style:AnsiStyle):void`
- `full_encode():String`
- `diff_encode( prev:ScreenBuffer):String`
- `resize(new_w:long long, new_h:long long):bool`
