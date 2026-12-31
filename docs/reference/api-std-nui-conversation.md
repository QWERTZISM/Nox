# `std/nui/conversation.nx`

Import: `import "std/nui/conversation.nx";` (or the `std:` form where documented in STDLIB.md/NUI.md/WEB.md).

Declarations: 1 top-level, 12 methods.

- `class NuiConversation` — `class NuiConversation extends NuiChrome {`

## Methods

- `chat_bubble(name:string,text:string,mine:bool, time_text:string):void`
- `chat_message(name:string,text:string, time_text:string):void`
- `composer(id_label:string,value:string, placeholder:string):NuiTextResult`
- `comment(name:string,text:string, time_text:string,likes:int):bool`
- `reasoning_card(title:string,body:string, open:bool):bool`
- `tool_call_card(name:string,args:string, result_text:string,status:int):void`
- `agent_plan(steps_text:string, done_count:int):void`
- `source_list(sources_text:string):int`
- `citation_chip(index:int,label:string):bool`
- `voice_recorder(recording:bool, seconds:double):bool`
- `voice_note(duration:double,progress:double, playing:bool):bool`
- `voice_session(names_text:string, muted:bool):bool`
