# `std/nui/osdepth.nx`

Import: `import "std/nui/osdepth.nx";` (or the `std:` form where documented in STDLIB.md/NUI.md/WEB.md).

Declarations: 22 top-level, 0 methods.

- `function nui_a11y_sanitize` — `function nui_a11y_sanitize(text:string):String {`
- `function nui_a11y_add` — `function nui_a11y_add(tree:string,depth:int,role:string, name:string,value:string,focusable:bool):String {`
- `function nui_a11y_count` — `function nui_a11y_count(tree:string):int {`
- `function nui_a11y_field` — `function nui_a11y_field(tree:string,index:int,field:int):string {`
- `function nui_a11y_role` — `function nui_a11y_role(tree:string,index:int):string {`
- `function nui_a11y_name` — `function nui_a11y_name(tree:string,index:int):string {`
- `function nui_a11y_focusable` — `function nui_a11y_focusable(tree:string,index:int):bool {`
- `function nui_a11y_focus_next` — `function nui_a11y_focus_next(tree:string,current:int):int {`
- `function nui_a11y_focus_prev` — `function nui_a11y_focus_prev(tree:string,current:int):int {`
- `function nui_a11y_find` — `function nui_a11y_find(tree:string,role:string,name:string):int {`
- `function nui_ime_compose` — `function nui_ime_compose(dead:int,code:int):int {`
- `function nui_ime_is_dead` — `function nui_ime_is_dead(code:int):bool {`
- `function nui_ime_encode` — `function nui_ime_encode(cp:int):String {`
- `function nui_ime_feed` — `function nui_ime_feed(preedit:string,code:int):String {`
- `function nui_ime_committed` — `function nui_ime_committed(result:string):string {`
- `function nui_ime_preedit` — `function nui_ime_preedit(result:string):string {`
- `function nui_uri_list_format` — `function nui_uri_list_format(uris:string):String {`
- `function nui_uri_list_parse` — `function nui_uri_list_parse(payload:string):String {`
- `function nui_uri_list_count` — `function nui_uri_list_count(payload:string):int {`
- `function nui_target_negotiate` — `function nui_target_negotiate(offered:string, wanted:string):string {`
- `function nui_file_uri_path` — `function nui_file_uri_path(uri:string):String {`
- `function nui_hex_val` — `function nui_hex_val(b:int):int {`
