# `std/nui/complete3.nx`

Import: `import "std/nui/complete3.nx";` (or the `std:` form where documented in STDLIB.md/NUI.md/WEB.md).

Declarations: 1 top-level, 35 methods.

- `class NuiComplete3` — `class NuiComplete3 extends NuiComplete2 {`

## Methods

- `streaming_text(text:string,shown:int, streaming:bool):bool`
- `attachment_list(names:string,sizes:string):String`
- `reaction_bar(labels:string,counts:string, active:string):String`
- `typing_indicator(name:string):void`
- `mention_picker(people:string,query:string):int`
- `slash_menu(commands:string,descriptions:string, query:string):int`
- `message_actions(actions:string):int`
- `thread_view(authors:string,messages:string):void`
- `emoji_category():int`
- `emoji_picker_full(selected:int,query:string, recent:string):int`
- `sticker_picker(labels:string,selected:int):int`
- `icon_picker(selected:int):int`
- `font_picker(fonts:string,selected:int):int`
- `language_picker(languages:string, selected:int):int`
- `clipboard_field(label:string,value:string):String`
- `ime_composition(committed:string,preedit:string, candidates:string,selected:int):int`
- `a11y_label(role:string,name:string,value:string, focused:bool):void`
- `hidpi_picker(current:double):double`
- `renderer_status(frame_ms:double):void`
- `rtl_text(text:string):void`
- `font_weight_picker(selected:int):int`
- `drag_drop_target(label:string,payload:string, armed:bool):bool`
- `window_controls(title:string):int`
- `resize_handle(label:string,size:double, min_v:double,max_v:double):double`
- `notification_center(items:string):int`
- `command_bar(groups:string):int`
- `ribbon(tabs:string,tools:string, active_tab:int):int`
- `ribbon_tab():int`
- `property_grid(pairs:string):int`
- `wizard_steps(steps:string,current:int):int`
- `shortcuts_dialog(pairs:string):void`
- `about_dialog(app:string,version:string, blurb:string):bool`
- `theme_editor(dark:bool,accent:int):int`
- `onboarding_checklist(items:string, state:string):String`
- `settings_search(query:string,settings:string):int`
