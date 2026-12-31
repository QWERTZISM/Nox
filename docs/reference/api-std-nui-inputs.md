# `std/nui/inputs.nx`

Import: `import "std/nui/inputs.nx";` (or the `std:` form where documented in STDLIB.md/NUI.md/WEB.md).

Declarations: 1 top-level, 15 methods.

- `class NuiInputs` — `class NuiInputs extends NuiOverlays {`

## Methods

- `text_area(id_label:string,placeholder:string, value:string,height:double):String`
- `search_field(id_label:string,placeholder:string, value:string):String`
- `number_field(label:string,value:double, min_v:double,max_v:double,step:double,decimals:int):double`
- `stepper(label:string,value:int,min_v:int, max_v:int):int`
- `segmented(options_text:string,selected:int):int`
- `rating(label:string,value:int,max_stars:int):int`
- `otp_field(id_label:string,value:string, digits:int):String`
- `select(label:string,options_text:string, selected:int):int`
- `combobox(label:string,options_text:string, selected:int):int`
- `multi_select(label:string,options_text:string, checks_text:string):String`
- `tags_input(id_label:string, tags_text:string):String`
- `date_picker(year:int,month:int,day:int):NuiDate`
- `time_picker(hour:int,minute:int):NuiTime`
- `color_picker(color:int):int`
- `emoji_picker(selected:int):int`
