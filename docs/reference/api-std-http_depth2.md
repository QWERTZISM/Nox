# `std/http_depth2.nx`

Import: `import "std/http_depth2.nx";` (or the `std:` form where documented in STDLIB.md/NUI.md/WEB.md).

Declarations: 15 top-level, 0 methods.

- `function hd_validate_header` — `function hd_validate_header(name:string,value:string) :Result<long long,int> {`
- `function hdi_validate_headers` — `function hdi_validate_headers(headers:PyHeaders) :Result<long long,int> {`
- `function hd_reason_phrase` — `function hd_reason_phrase(status:long long):string {`
- `function hdi_no_body_status` — `function hdi_no_body_status(status:long long):bool {`
- `function hd_serialize_request` — `function hd_serialize_request(method:string, target:string,version:string, headers:PyHeaders,body:String,chunked:bool, trailers:PyHeaders):Result<String,int> {`
- `function hd_serialize_response` — `function hd_serialize_response(status:long long, reason:string,version:string, headers:PyHeaders,body:String,chunked:bool, trailers:PyHeaders,request_method:string) :Result<String,int> {`
- `function hdi_parse_message` — `function hdi_parse_message(data:String,is_request:bool, request_method:string,max_head:long long, max_body:long long):Result<HttpMessage,int> {`
- `function hd_parse_request_limits` — `function hd_parse_request_limits(data:String, max_head:long long,max_body:long long) :Result<HttpMessage,int> {`
- `function hd_parse_request` — `function hd_parse_request(data:String) :Result<HttpMessage,int> {`
- `function hd_parse_response_limits` — `function hd_parse_response_limits(data:String, request_method:string,max_head:long long, max_body:long long):Result<HttpMessage,int> {`
- `function hd_parse_response` — `function hd_parse_response(data:String, request_method:string):Result<HttpMessage,int> {`
- `class HttpRedirect` — `class HttpRedirect {`
- `function hd_is_redirect_status` — `function hd_is_redirect_status(status:long long):bool {`
- `function hd_redirect_decision` — `function hd_redirect_decision(status:long long, method:string,location:string, current_url:string):Result<HttpRedirect,int> {`
- `function hdi_redirect_finish` — `function hdi_redirect_finish(status:long long, method:string,url:String,strip:bool) :HttpRedirect {`
