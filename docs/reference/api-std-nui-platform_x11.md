# `std/nui/platform_x11.nx`

Import: `import "std/nui/platform_x11.nx";` (or the `std:` form where documented in STDLIB.md/NUI.md/WEB.md).

Declarations: 38 top-level, 4 methods.

- `function nui_x11_make_buffer` — `function nui_x11_make_buffer(n:long long):string {`
- `function nui_x11_read_int` — `function nui_x11_read_int(buf:string,offset:int):int {`
- `function nui_window_open` — `function nui_window_open(title:string,w:int,h:int,scale:double):bool {`
- `function nui_window_open_display` — `function nui_window_open_display(title:string,w:int,h:int,scale:double,display_name:string):bool {`
- `function nui_window_is_open` — `function nui_window_is_open():bool {return nui_x11_open;}`
- `function nui_window_resized` — `function nui_window_resized():bool {`
- `function nui_window_width` — `function nui_window_width():int {`
- `function nui_window_height` — `function nui_window_height():int {`
- `function nui_window_close` — `function nui_window_close():void {`
- `function nui_sleep_ms` — `function nui_sleep_ms(ms:int):void {`
- `function nui_window_poll` — `function nui_window_poll():NuiInput {`
- `function nui_window_present` — `function nui_window_present(pixels:Vector<int>,w:int,h:int):void {`
- `function nui_x11_atom` — `function nui_x11_atom(name:string):long long {`
- `function nui_x11_read_long` — `function nui_x11_read_long(buf:string,offset:int):long long {`
- `function nui_x11_make_zero_buffer` — `function nui_x11_make_zero_buffer(size:long long):string {`
- `class NuiX11Buffer` — `class NuiX11Buffer {`
- `function nui_x11_read_property` — `function nui_x11_read_property(win:long long, property:long long):String {`
- `function nui_x11_serve_selection` — `function nui_x11_serve_selection():void {`
- `function nui_x11_take_selection` — `function nui_x11_take_selection():void {`
- `function nui_x11_handle_client_message` — `function nui_x11_handle_client_message():bool {`
- `function nui_os_announce` — `function nui_os_announce():void {`
- `function nui_window_id` — `function nui_window_id():long long {return nui_x11_win;}`
- `function nui_clipboard_set_os` — `function nui_clipboard_set_os(text:string):bool {`
- `function nui_clipboard_owned_os` — `function nui_clipboard_owned_os():bool {`
- `function nui_clipboard_get_os` — `function nui_clipboard_get_os():String {`
- `function nui_dnd_send_drop` — `function nui_dnd_send_drop(target:long long,uris:string):bool {`
- `function nui_dnd_take_uris` — `function nui_dnd_take_uris():String {`
- `function nui_dnd_is_active` — `function nui_dnd_is_active():bool {return nui_os_dnd_active;}`
- `function nui_ime_open_os` — `function nui_ime_open_os():bool {`
- `function nui_ime_is_xim` — `function nui_ime_is_xim():bool {return nui_os_xic!=0;}`
- `function nui_x11_ime_key` — `function nui_x11_ime_key(count:int):void {`
- `function nui_ime_feed_os` — `function nui_ime_feed_os(code:int):void {`
- `function nui_ime_preedit_os` — `function nui_ime_preedit_os():string {return nui_os_ime_preedit;}`
- `function nui_ime_take_committed` — `function nui_ime_take_committed():String {`
- `function nui_a11y_publish_os` — `function nui_a11y_publish_os(tree:string):bool {`
- `function nui_a11y_readback_os` — `function nui_a11y_readback_os():String {`
- `function nui_x11_display` — `function nui_x11_display():long long {return nui_x11_dpy;}`
- `function nui_clock_us` — `function nui_clock_us():long long {`

## Methods

- `put_byte(offset:long long,value:int):void`
- `put(offset:long long,value:long long):void`
- `put_int32(offset:long long,value:int):void`
- `text():string`
