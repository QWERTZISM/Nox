# `std/mcp.nx`

Import: `import "std/mcp.nx";` (or the `std:` form where documented in STDLIB.md/NUI.md/WEB.md).

Declarations: 10 top-level, 15 methods.

- `function mcp_latest_protocol_version` — `function mcp_latest_protocol_version():string {`
- `function mcp_resource_not_found_code` — `function mcp_resource_not_found_code():long long {`
- `class McpPendingCall` — `class McpPendingCall {`
- `class McpOutcome` — `class McpOutcome {`
- `function mcp_tool_text_result` — `function mcp_tool_text_result(id:PyJsonValue, text:string,is_error:bool):String {`
- `function mcpi_get_string` — `function mcpi_get_string(value:PyJsonValue,key:string) :Option<String> {`
- `function mcpi_kind_name` — `function mcpi_kind_name(kind:long long):string {`
- `function mcpi_type_ok` — `function mcpi_type_ok(want:string,kind:long long) :bool {`
- `function mcpi_validate_arguments` — `function mcpi_validate_arguments(schema:PyJsonValue, arguments:PyJsonValue):String {`
- `class McpServer` — `class McpServer {`

## Methods

- `fill(slot:long long,text:String) :void`
- `text():String`
- `set_instructions(text:string):void`
- `is_initialized():bool`
- `is_ready():bool`
- `cancelled_count():long long`
- `tool_count():long long`
- `resource_count():long long`
- `prompt_count():long long`
- `negotiated_version():String`
- `client_name_text():String`
- `add_tool(name:string, description:string, input_schema_json:string):bool`
- `add_resource(uri:string,name:string, description:string,mime_type:string, text:string):bool`
- `add_prompt(name:string, description:string,arguments_json:string, template:string):bool`
- `handle_message(text:string) :McpOutcome`
