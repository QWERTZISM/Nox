# `std/web/http_parse.nx`

Import: `import "std/web/http_parse.nx";` (or the `std:` form where documented in STDLIB.md/NUI.md/WEB.md).

Declarations: 16 top-level, 0 methods.

- `function web_reason` — `function web_reason(status:long long):string {`
- `function web_response_bytes` — `function web_response_bytes(ctx:WebContext,keep_alive:bool):String {`
- `function web_response_bytes_dated` — `function web_response_bytes_dated(ctx:WebContext, keep_alive:bool,date_text:string):String {`
- `function web_error_bytes` — `function web_error_bytes(status:long long,message:string):String {`
- `function web_is_token_byte` — `function web_is_token_byte(b:unsigned char):bool {`
- `function web_eq_ci` — `function web_eq_ci(text:String,word:string):bool {`
- `function web_parse_cl` — `function web_parse_cl(text:String):long long {`
- `function web_parse_request` — `function web_parse_request(buffer:String,max_header:long long, max_body:long long, remote:String,ctx:WebContext):WebContext {`
- `function web_split_lines` — `function web_split_lines(text:String):Vector<string> {`
- `function web_chunked_consumed` — `function web_chunked_consumed(buffer:String, start:long long, max_body:long long):long long {`
- `function web_decode_chunked` — `function web_decode_chunked(buffer:String,start:long long, cap:long long):String {`
- `function web_parse_hex` — `function web_parse_hex(text:string):long long {`
- `function web_lf_to_crlf` — `function web_lf_to_crlf(text:String):String {`
- `function web_maybe_gzip` — `function web_maybe_gzip(ctx:WebContext):WebContext {`
- `function web_read_file` — `function web_read_file(path:string):Result<String,int> {`
- `function web_content_type` — `function web_content_type(path:string):string {`
