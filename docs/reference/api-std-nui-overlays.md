# `std/nui/overlays.nx`

Import: `import "std/nui/overlays.nx";` (or the `std:` form where documented in STDLIB.md/NUI.md/WEB.md).

Declarations: 1 top-level, 11 methods.

- `class NuiOverlays` — `class NuiOverlays extends NuiBasics {`

## Methods

- `menu(label:string,options_text:string):int`
- `context_menu(options_text:string):int`
- `command_palette(options_text:string, open:bool):NuiPaletteResult`
- `popover(label:string,title:string,body:string, open:bool):bool`
- `sheet_begin(title:string,open:bool):bool`
- `sheet_end():void`
- `toast(text:string,kind:int,age:double):void`
- `alert(text:string,kind:int):bool`
- `dialog_begin(title:string,open:bool):bool`
- `dialog_end():void`
- `end_frame():void`
