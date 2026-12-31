# `std/http_depth2_core.nx`

Import: `import "std/http_depth2_core.nx";` (or the `std:` form where documented in STDLIB.md/NUI.md/WEB.md).

Declarations: 30 top-level, 2 methods.

- `function hdi_drop_headers` — `function hdi_drop_headers(headers:PyHeaders):void {`
- `function hdi_drop_string` — `function hdi_drop_string(text:String):void {`
- `function hd_max_head_bytes` — `function hd_max_head_bytes():long long {return 65536;}`
- `function hd_max_headers` — `function hd_max_headers():long long {return 100;}`
- `function hd_max_line_bytes` — `function hd_max_line_bytes():long long {return 8192;}`
- `function hd_max_body_bytes` — `function hd_max_body_bytes():long long {return 67108864;}`
- `function hdi_is_tchar` — `function hdi_is_tchar(b:unsigned char):bool {`
- `function hdi_is_token` — `function hdi_is_token(text:String):bool {`
- `function hdi_is_field_byte` — `function hdi_is_field_byte(b:unsigned char):bool {`
- `function hdi_validate_header` — `function hdi_validate_header(name:String,value:String) :Result<long long,int> {`
- `function hdi_lower` — `function hdi_lower(text:String):String {`
- `function hdi_eq_ci` — `function hdi_eq_ci(text:String,word:string):bool {`
- `function hdi_trim_ows` — `function hdi_trim_ows(text:String):String {`
- `function hdi_split` — `function hdi_split(text:String,delim:unsigned char) :Vector<String> {`
- `function hdi_parse_uint` — `function hdi_parse_uint(text:String):long long {`
- `function hdi_parse_hex` — `function hdi_parse_hex(text:String):long long {`
- `function hdi_hex_lower` — `function hdi_hex_lower(value:unsigned long long, digits:long long):String {`
- `class HttpMessage` — `class HttpMessage {`
- `function hdi_scan_head` — `function hdi_scan_head(data:String,lo:long long, max_head:long long):long long {`
- `function hdi_parse_headers` — `function hdi_parse_headers(data:String,lo:long long, hi:long long):Result<PyHeaders,int> {`
- `class HdiFraming` — `class HdiFraming {`
- `function hdi_framing` — `function hdi_framing(headers:PyHeaders) :Result<HdiFraming,int> {`
- `function hdi_connection_tokens` — `function hdi_connection_tokens(headers:PyHeaders) :Vector<String> {`
- `function hd_keep_alive` — `function hd_keep_alive(version:string,headers:PyHeaders, framing:string):bool {`
- `class HttpPipelineDecision` — `class HttpPipelineDecision {`
- `function hd_pipeline_decision` — `function hd_pipeline_decision(msg:HttpMessage) :HttpPipelineDecision {`
- `class HttpChunked` — `class HttpChunked {`
- `function hdi_chunk_extensions` — `function hdi_chunk_extensions(text:String) :Result<Vector<String>,int> {`
- `function hd_chunk_decode` — `function hd_chunk_decode(data:String,max_body:long long) :Result<HttpChunked,int> {`
- `function hd_chunk_encode` — `function hd_chunk_encode(body:String, chunk_size:long long, trailers:PyHeaders):Result<String,int> {`

## Methods

- `header(name:string) :Option<String>`
- `leftover(data:String):String`
