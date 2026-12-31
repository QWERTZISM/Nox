# `std/tui.nx`

Import: `import "std/tui.nx";` (or the `std:` form where documented in STDLIB.md/NUI.md/WEB.md).

Declarations: 2 top-level, 47 methods.

- `class TuiApp` — `class TuiApp {`
- `function tui_new` — `function tui_new():TuiApp {`

## Methods

- `init_root():void`
- `set_size(w:long long,h:long long) :bool`
- `frame_width():long long`
- `frame_height():long long`
- `render_frame():void`
- `screen_clone():ScreenBuffer`
- `widget_count():long long`
- `root_index():long long`
- `focus_index():long long`
- `quit_requested():bool`
- `request_quit():void`
- `set_ctrl_c_quit(on:bool):void`
- `set_escape_quit(on:bool):void`
- `last_action_text():String`
- `clear_action():void`
- `rect_of(index:long long):String`
- `kind_of(index:long long) :long long`
- `list_count(index:long long) :long long`
- `app_cursor_x():long long`
- `app_cursor_y():long long`
- `app_cursor_visible():bool`
- `add_row(parent:long long) :long long`
- `add_col(parent:long long) :long long`
- `add_box(parent:long long, title:String):long long`
- `add_text(parent:long long, text:String):long long`
- `add_list(parent:long long) :long long`
- `add_input(parent:long long, placeholder:String):long long`
- `add_progress(parent:long long) :long long`
- `list_add_item(index:long long, item:String):long long`
- `list_clear(index:long long):void`
- `list_selected(index:long long) :long long`
- `list_set_selected(index:long long, selected:long long):void`
- `list_item_text(index:long long, item:long long):String`
- `set_text(index:long long, text:String):void`
- `text_of(index:long long):String`
- `set_fixed(index:long long, size:long long):void`
- `set_flex(index:long long, weight:long long):void`
- `set_gap(index:long long, gap:long long):void`
- `set_style(index:long long, style:AnsiStyle):void`
- `set_wrap(index:long long, wrap:bool):void`
- `set_progress(index:long long, permille:long long):void`
- `progress_value(index:long long) :long long`
- `set_focus(index:long long):bool`
- `focus_next():void`
- `focus_prev():void`
- `render(buf:ScreenBuffer) :ScreenBuffer`
- `handle_event(event:TermEvent) :bool`
