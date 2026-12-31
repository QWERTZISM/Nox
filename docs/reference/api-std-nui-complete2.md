# `std/nui/complete2.nx`

Import: `import "std/nui/complete2.nx";` (or the `std:` form where documented in STDLIB.md/NUI.md/WEB.md).

Declarations: 1 top-level, 23 methods.

- `class NuiComplete2` — `class NuiComplete2 extends NuiComplete {`

## Methods

- `zoomable_chart(title:string,values:string, height:double):double`
- `candlestick_interactive(title:string,data:string, height:double):int`
- `box_plot(title:string,data:string, height:double):void`
- `bullet_chart(label:string,value:double, target:double,max_v:double):void`
- `waterfall_chart(title:string,values:string, height:double):void`
- `chart_legend(labels:string, visible:string):String`
- `kanban_card_detail(title:string,labels:string, checklist:string,state:string):String`
- `kanban_add_submitted():bool`
- `kanban_add_card(column:string,draft:string):String`
- `node_editor_ports(nodes:string,edges:string, height:double):String`
- `node_minimap(nodes:string,height:double):void`
- `milestone_list(items:string,done_count:int):void`
- `capacity_bar(label:string,segments:string, limit:double):void`
- `slope_chart(title:string,labels:string, before:string,after:string,height:double):void`
- `contribution_heatmap(title:string,values:string):int`
- `time_range_picker(start_hour:double, end_hour:double):double`
- `tab_overflow(hidden:int):bool`
- `split_view(ratio:double,vertical:bool, height:double):double`
- `breadcrumb_overflow(path:string,max_shown:int):int`
- `image_viewer(title:string,zoom:double, height:double):double`
- `audio_waveform(samples:string,position:double, height:double):double`
- `video_player(title:string,position:double, playing:bool,height:double):bool`
- `map_view(pins:string,zoom:double, height:double):int`
