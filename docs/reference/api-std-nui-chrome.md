# `std/nui/chrome.nx`

Import: `import "std/nui/chrome.nx";` (or the `std:` form where documented in STDLIB.md/NUI.md/WEB.md).

Declarations: 4 top-level, 21 methods.

- `struct NuiDateRange` — `struct NuiDateRange {`
- `struct NuiRange` — `struct NuiRange {`
- `class NuiChrome` — `class NuiChrome extends NuiPlanning {`
- `function nui_key_name` — `function nui_key_name(key:int):string {`

## Methods

- `money_field(label:string,value:double, currency:string):double`
- `shortcut_recorder(id_label:string, shortcut:string):String`
- `dropzone(label:string,height:double):bool`
- `date_range_picker(start:NuiDate, finish:NuiDate):NuiDateRange`
- `split_button(label:string, options_text:string):int`
- `toggle_button(label:string,active:bool):bool`
- `menu_bar(menus_text:string):int`
- `toolbar(tools_text:string):int`
- `status_bar(left:string,right:string):void`
- `document_tabs(titles_text:string, selected:int):int`
- `document_tab_closed():int`
- `docking_panels(titles_text:string,active:int, height:double):int`
- `guided_tour(step:int,total:int,title:string, body:string):int`
- `canvas_begin(id_label:string, height:double):NuiRect`
- `canvas_end():void`
- `canvas_fill(canvas:NuiRect,x:double,y:double, w:double,h:double,color:int):void`
- `canvas_rounded(canvas:NuiRect,x:double,y:double, w:double,h:double,radius:double,color:int):void`
- `canvas_circle(canvas:NuiRect,cx:double, cy:double,radius:double,color:int):void`
- `canvas_ring(canvas:NuiRect,cx:double,cy:double, radius:double,thickness:double,color:int):void`
- `canvas_line(canvas:NuiRect,x0:double,y0:double, x1:double,y1:double,thickness:double,color:int):void`
- `canvas_text(canvas:NuiRect,x:double,y:double, text:string,size:double,color:int):void`
