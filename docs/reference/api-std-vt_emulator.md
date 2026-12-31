# `std/vt_emulator.nx`

Import: `import "std/vt_emulator.nx";` (or the `std:` form where documented in STDLIB.md/NUI.md/WEB.md).

Declarations: 1 top-level, 28 methods.

- `class VtEmulator` — `class VtEmulator {`

## Methods

- `init_screens():void`
- `width():long long`
- `height():long long`
- `cursor_x():long long`
- `cursor_y():long long`
- `in_alt_screen():bool`
- `is_cursor_visible():bool`
- `is_bracketed_paste():bool`
- `is_app_cursor_keys():bool`
- `mouse_mode_value():long long`
- `is_wrap_pending():bool`
- `scroll_region_top():long long`
- `scroll_region_bottom() :long long`
- `current_style():AnsiStyle`
- `title_text():String`
- `hyperlink_uri():String`
- `cwd_uri_text():String`
- `bells():long long`
- `ignored():long long`
- `clipboard_payloads() :long long`
- `parser_state():long long`
- `cell_at(x:long long, y:long long):Option<TermCell>`
- `line_text(y:long long) :String`
- `screen_clone():ScreenBuffer`
- `take_replies():String`
- `resize(new_w:long long, new_h:long long):bool`
- `feed_text(text:string):void`
- `feed(data:String):void`
