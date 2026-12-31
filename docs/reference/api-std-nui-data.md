# `std/nui/data.nx`

Import: `import "std/nui/data.nx";` (or the `std:` form where documented in STDLIB.md/NUI.md/WEB.md).

Declarations: 1 top-level, 17 methods.

- `class NuiData` — `class NuiData extends NuiNavigation {`

## Methods

- `table(headers:string,rows:string,selected:int, sort_col:int,sort_asc:bool,height:double):NuiTableResult`
- `data_grid(headers:string,rows:string,selected:int, filter:string,height:double):int`
- `tree_table(rows:string,expanded:string, height:double):String`
- `list_view(items:string,selected:int, height:double):int`
- `file_browser(path:string,entries:string, selected:int,height:double):int`
- `file_browser_opened():bool`
- `description_list(pairs:string):void`
- `timeline(items:string):void`
- `stat_card(label:string,value:string,delta:string, positive:bool):void`
- `avatar(name:string,size:double):void`
- `avatar_group(names:string,size:double):void`
- `empty_state(title:string,body:string, action:string):bool`
- `skeleton(lines:int):void`
- `spinner(label:string):void`
- `divider(label:string):void`
- `divider_vertical(height:double):void`
- `carousel(items:string,index:int, height:double):int`
