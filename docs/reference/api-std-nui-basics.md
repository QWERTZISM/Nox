# `std/nui/basics.nx`

Import: `import "std/nui/basics.nx";` (or the `std:` form where documented in STDLIB.md/NUI.md/WEB.md).

Declarations: 1 top-level, 26 methods.

- `class NuiBasics` — `class NuiBasics extends NuiCore {`

## Methods

- `heading(text:string,level:int):void`
- `text(text:string):void`
- `secondary(text:string):void`
- `label(text:string):void`
- `paragraph(text:string):void`
- `button(label:string):bool`
- `button_primary(label:string):bool`
- `button_ghost(label:string):bool`
- `button_danger(label:string):bool`
- `button_variant(label:string,variant:int):bool`
- `icon_button(icon:int):bool`
- `draw_icon(icon:int,x:double,y:double,size:double,color:int):void`
- `toggle(label:string,value:bool):bool`
- `checkbox(label:string,value:bool):bool`
- `radio(label:string,selected:bool):bool`
- `slider(label:string,value:double,min_v:double,max_v:double):double`
- `progress(value:double):void`
- `badge(text:string):void`
- `tag(text:string):void`
- `separator():void`
- `card_begin(pad:double,gap:double):void`
- `card_end():void`
- `text_field(id_label:string,placeholder:string,value:string):String`
- `text_field_w(id_label:string,placeholder:string,value:string,width:double):String`
- `scroll_begin(id_label:string,height:double):void`
- `scroll_end():void`
