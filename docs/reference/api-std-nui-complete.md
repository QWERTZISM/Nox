# `std/nui/complete.nx`

Import: `import "std/nui/complete.nx";` (or the `std:` form where documented in STDLIB.md/NUI.md/WEB.md).

Declarations: 8 top-level, 22 methods.

- `function nui_split_char` — `function nui_split_char(text:string,sep:int):Vector<string> {`
- `function nui_count_occurrences` — `function nui_count_occurrences(text:string,needle:string):int {`
- `function nui_replace_all` — `function nui_replace_all(text:string,needle:string,repl:string):String {`
- `function nui_multi_insert` — `function nui_multi_insert(text:string,cursors:string,code:int):String {`
- `function nui_parse_int` — `function nui_parse_int(text:string):int {`
- `function nui_file_ext` — `function nui_file_ext(name:string):string {`
- `function nui_is_dir_entry` — `function nui_is_dir_entry(name:string):bool {`
- `class NuiComplete` — `class NuiComplete extends NuiCreative {`

## Methods

- `file_dialog_confirmed():bool`
- `file_dialog(title:string,path:string, entries:string,selected:int,kind:int):int`
- `file_dialog_open(title:string,path:string, entries:string,selected:int):int`
- `folder_picker(title:string,path:string, entries:string,selected:int):int`
- `file_dialog_save(title:string,path:string, entries:string,filename:string):String`
- `recent_files(title:string,paths:string, pinned:string):String`
- `grid_selection():String`
- `grid_editor(headers:string,rows:string, selection:string,pinned:int,height:double):String`
- `column_chooser(columns:string, visible:string):String`
- `filter_bar(query:string,count:int):String`
- `bulk_action_bar(selected_count:int, actions:string):int`
- `export_menu(formats:string):int`
- `row_detail(title:string,pairs:string):bool`
- `find_nav():int`
- `find_bar(text:string,query:string):String`
- `replace_bar(text:string,query:string, replacement:string):String`
- `editor_minimap(text:string,scroll_line:int, visible_lines:int,height:double):int`
- `multi_cursors():String`
- `multi_cursor_editor(text:string,cursors:string, height:double):String`
- `outline_view(symbols:string,selected:int):int`
- `problems_panel(problems:string):int`
- `snippet_picker(snippets:string):int`
