# `std/jsonrpc.nx`

Import: `import "std/jsonrpc.nx";` (or the `std:` form where documented in STDLIB.md/NUI.md/WEB.md).

Declarations: 19 top-level, 3 methods.

- `function jsonrpc_parse_error_code` — `function jsonrpc_parse_error_code():long long {`
- `function jsonrpc_invalid_request_code` — `function jsonrpc_invalid_request_code():long long {`
- `function jsonrpc_method_not_found_code` — `function jsonrpc_method_not_found_code():long long {`
- `function jsonrpc_invalid_params_code` — `function jsonrpc_invalid_params_code():long long {`
- `function jsonrpc_internal_error_code` — `function jsonrpc_internal_error_code():long long {`
- `function jsonrpc_server_error_code` — `function jsonrpc_server_error_code():long long {`
- `class JsonRpcEntry` — `class JsonRpcEntry {`
- `class JsonRpcMessage` — `class JsonRpcMessage {`
- `function jsonrpc_id_valid` — `function jsonrpc_id_valid(id:PyJsonValue):bool {`
- `function jsonrpc_error_entry` — `function jsonrpc_error_entry(code:long long, message:string,id:PyJsonValue):JsonRpcEntry {`
- `function jsonrpc_entry_from_value` — `function jsonrpc_entry_from_value(value:PyJsonValue) :JsonRpcEntry {`
- `function jsonrpc_parse_message` — `function jsonrpc_parse_message(text:string) :JsonRpcMessage {`
- `function jsonrpc_result_text` — `function jsonrpc_result_text(id:PyJsonValue, result:PyJsonValue):String {`
- `function jsonrpc_error_value` — `function jsonrpc_error_value(code:long long, message:string):PyJsonValue {`
- `function jsonrpc_error_text` — `function jsonrpc_error_text(id:PyJsonValue, code:long long,message:string):String {`
- `function jsonrpc_error_data_text` — `function jsonrpc_error_data_text(id:PyJsonValue, code:long long,message:string, data:PyJsonValue):String {`
- `function jsonrpc_request_text` — `function jsonrpc_request_text(method:string, params:PyJsonValue,id:PyJsonValue):String {`
- `function jsonrpc_notification_text` — `function jsonrpc_notification_text(method:string, params:PyJsonValue):String {`
- `function jsonrpc_join_batch` — `function jsonrpc_join_batch(responses:Vector<String>) :String {`

## Methods

- `is_notification():bool`
- `error_text():String`
- `entry_count():long long`
