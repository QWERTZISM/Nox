# `std/ui_host.nx`

Import: `import "std/ui_host.nx";` (or the `std:` form where documented in STDLIB.md/NUI.md/WEB.md).

Declarations: 27 top-level, 13 methods.

- `function ui_host_capabilities` — `function ui_host_capabilities():String {`
- `function ui_tray_supported` — `function ui_tray_supported():bool {return false;}`
- `function ui_tray_status` — `function ui_tray_status():String {`
- `function ui_tray_set_tooltip` — `function ui_tray_set_tooltip(text:string) :Result<long long,int> {`
- `function ui_tray_set_icon` — `function ui_tray_set_icon(path:string) :Result<long long,int> {`
- `function uihi_has_control` — `function uihi_has_control(text:string, allow_newline:bool):bool {`
- `function uihi_contains` — `function uihi_contains(text:String, needle:string):bool {`
- `function ui_url_scheme` — `function ui_url_scheme(url:string):String {`
- `function ui_url_allowed` — `function ui_url_allowed(url:string):bool {`
- `function ui_parse_color_scheme` — `function ui_parse_color_scheme(text:String):long long {`
- `function ui_parse_gtk_theme_dark` — `function ui_parse_gtk_theme_dark(text:String):bool {`
- `function uihi_run` — `function uihi_run(argv:Vector<String>,input:String) :Result<PyCompletedProcess,int> {`
- `function uihi_run_checked` — `function uihi_run_checked(argv:Vector<String>, input:String):Result<long long,int> {`
- `function uihi_argv1` — `function uihi_argv1(tool:string,a:string) :Vector<String> {`
- `function ui_notify_app` — `function ui_notify_app(app:string,title:string, body:string,urgency:string,expire_ms:long long) :Result<long long,int> {`
- `function ui_notify` — `function ui_notify(title:string,body:string) :Result<long long,int> {`
- `function ui_open_url` — `function ui_open_url(url:string) :Result<long long,int> {`
- `function ui_open_file` — `function ui_open_file(path:string) :Result<long long,int> {`
- `function ui_dark_mode` — `function ui_dark_mode():Result<long long,int> {`
- `function uihi_wayland` — `function uihi_wayland():bool {`
- `function ui_clipboard_set_external` — `function ui_clipboard_set_external(text:String) :Result<long long,int> {`
- `function ui_clipboard_get_external` — `function ui_clipboard_get_external() :Result<String,int> {`
- `function uihi_make_buffer` — `function uihi_make_buffer(n:long long):string {`
- `function uihi_make_zero_buffer` — `function uihi_make_zero_buffer(n:long long):string {`
- `class UiHostBuffer` — `class UiHostBuffer {`
- `class UiHostSession` — `class UiHostSession {`
- `function ui_host_open` — `function ui_host_open(display:string) :Result<UiHostSession,int> {`

## Methods

- `put_byte(offset:long long, value:int):void`
- `put(offset:long long, value:long long):void`
- `put_int32(offset:long long, value:int):void`
- `text():string`
- `is_open():bool`
- `clipboard_set(text:string) :Result<long long,int>`
- `clipboard_set_primary( text:string):Result<long long,int>`
- `clipboard_owned():bool`
- `pump(timeout_ms:long long) :Result<long long,int>`
- `clipboard_get(timeout_ms:long long) :Result<String,int>`
- `clipboard_get_primary( timeout_ms:long long):Result<String,int>`
- `close():void`
- `open(display:string) :Result<UiHostSession,int>`
