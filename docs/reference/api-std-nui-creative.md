# `std/nui/creative.nx`

Import: `import "std/nui/creative.nx";` (or the `std:` form where documented in STDLIB.md/NUI.md/WEB.md).

Declarations: 3 top-level, 16 methods.

- `class NuiCreative` — `class NuiCreative extends NuiDevtools {`
- `function nui_gradient_color` — `function nui_gradient_color(t:double):int {`
- `function nui_dot_glyph` — `function nui_dot_glyph(code:int):int {`

## Methods

- `knob(label:string,value:double,min_v:double, max_v:double):double`
- `fader(label:string,value:double,min_v:double, max_v:double):double`
- `gradient_slider(label:string, value:double):double`
- `range_slider(label:string,lo:double,hi:double, min_v:double,max_v:double):NuiRange`
- `step_slider(label:string,value:int, steps:int):int`
- `palette_strip(colors_text:string, selected:int):int`
- `aspect_picker(selected:int):int`
- `seed_field(label:string,seed:int):int`
- `dot_matrix_chart(title:string,values:string, height:double):void`
- `dot_matrix_display(text:string):void`
- `annotation(text:string):void`
- `event_track(events_text:string):int`
- `readout(label:string,value:string, unit:string):void`
- `treemap(title:string,labels:string, values:string,height:double):void`
- `sankey(title:string,flows_text:string, height:double):void`
- `multi_series_chart(title:string, series_text:string,labels:string,height:double):void`
