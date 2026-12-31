# `std/web/context.nx`

Import: `import "std/web/context.nx";` (or the `std:` form where documented in STDLIB.md/NUI.md/WEB.md).

Declarations: 16 top-level, 30 methods.

- `function web_url_decode` — `function web_url_decode(text:string,plus_space:bool):String {`
- `function web_decode_range` — `function web_decode_range(path:String,lo:long long, hi:long long):string {`
- `function web_decode_text` — `function web_decode_text(text:string,plus_space:bool):string {`
- `function web_url_encode` — `function web_url_encode(text:string):String {`
- `function web_html_escape` — `function web_html_escape(text:string):String {`
- `function web_parse_pairs` — `function web_parse_pairs(text:string):Vector<string> {`
- `function web_pairs_get` — `function web_pairs_get(pairs:Vector<string>, name:string):Option<String> {`
- `class WebPart` — `class WebPart {`
- `class WebContext` — `class WebContext {`
- `function web_find` — `function web_find(haystack:String,needle:String, from:long long):long long {`
- `function web_find_ci` — `function web_find_ci(haystack:String,needle:string):long long {`
- `function web_disposition_value` — `function web_disposition_value(head:String,key:string):String {`
- `function web_session_encode` — `function web_session_encode(secret:string,payload:string):String {`
- `function web_session_decode` — `function web_session_decode(secret:string, value:string):Option<String> {`
- `function web_contains_ci` — `function web_contains_ci(text:String,needle:string):bool {`
- `function web_parse_events` — `function web_parse_events(text:String):Vector<long long> {`

## Methods

- `clone():WebPart`
- `ctx():Context`
- `set_ctx_value(name:string, value:string):void`
- `set_ctx_value_long(name:string, value:long long):void`
- `set_item(name:string,value:string):void`
- `get_item(name:string):Option<String>`
- `param(name:string):Option<String>`
- `param_or(name:string,fallback:string):String`
- `query(name:string):Option<String>`
- `query_or(name:string,fallback:string):String`
- `header(name:string):Option<String>`
- `form(name:string):Option<String>`
- `cookie(name:string):Option<String>`
- `set_cookie(name:string,value:string, max_age:long long,http_only:bool, secure:bool):void`
- `json_body():Result<PyJsonValue,long long>`
- `respond(status:long long,content_type:string, body:String):void`
- `text(status:long long,body:string):void`
- `html(status:long long,body:String):void`
- `json(status:long long,value:PyJsonValue):void`
- `json_error(status:long long,message:string):void`
- `redirect(location:string):void`
- `require_param(name:string):String`
- `require_query(name:string):String`
- `require_json_field(value:PyJsonValue, name:string):String`
- `multipart_parts():Vector<WebPart>`
- `set_session(secret:string,payload:string, max_age:long long):void`
- `session(secret:string):Option<String>`
- `upgrade_websocket():void`
- `upgrade_sse():void`
- `sse_send(event:string,data:string):void`
