# `std/http_depth2_state.nx`

Import: `import "std/http_depth2_state.nx";` (or the `std:` form where documented in STDLIB.md/NUI.md/WEB.md).

Declarations: 32 top-level, 10 methods.

- `class HttpCookie` — `class HttpCookie {`
- `function hdi_days_from_civil` — `function hdi_days_from_civil(y:long long,m:long long, d:long long):long long {`
- `function hd_parse_http_date` — `function hd_parse_http_date(text:string):long long {`
- `function hdi_cookie_default_path` — `function hdi_cookie_default_path(request_path:string) :String {`
- `function hd_cookie_domain_matches` — `function hd_cookie_domain_matches(host:string, domain:string):bool {`
- `function hd_cookie_path_matches` — `function hd_cookie_path_matches(request_path:string, cookie_path:string):bool {`
- `function hdi_cookie_value_ok` — `function hdi_cookie_value_ok(value:String):bool {`
- `function hd_cookie_parse_set_cookie` — `function hd_cookie_parse_set_cookie(value:string, request_host:string,request_path:string, now:long long):Result<HttpCookie,int> {`
- `function hdi_drop_cookie` — `function hdi_drop_cookie(cookie:HttpCookie):void {`
- `class HttpCookieJar` — `class HttpCookieJar {`
- `function hd_cookie_parse_header` — `function hd_cookie_parse_header(value:string) :Vector<HttpCookie> {`
- `function hd_content_encode` — `function hd_content_encode(body:String,encoding:string) :Result<String,int> {`
- `function hd_content_decode` — `function hd_content_decode(body:String,encoding:string, max_out:long long):Result<String,int> {`
- `function hd_content_decode_all` — `function hd_content_decode_all(body:String, header_value:string,max_out:long long) :Result<String,int> {`
- `function hd_negotiate_content_encoding` — `function hd_negotiate_content_encoding( accept_encoding:string):Result<String,int> {`
- `function hdi_parse_qvalue` — `function hdi_parse_qvalue(params:String):long long {`
- `class HttpRange` — `class HttpRange {`
- `function hd_parse_range` — `function hd_parse_range(value:string,total:long long) :Result<Vector<HttpRange>,int> {`
- `function hd_range_content_range` — `function hd_range_content_range(range:HttpRange, total:long long):String {`
- `function hd_range_unsatisfiable_content_range` — `function hd_range_unsatisfiable_content_range( total:long long):String {`
- `function hd_apply_range` — `function hd_apply_range(body:String,range:HttpRange) :Result<String,int> {`
- `function hd_etag_strong` — `function hd_etag_strong(body:String):String {`
- `function hd_etag_weak` — `function hd_etag_weak(body:String):String {`
- `function hd_etag_valid` — `function hd_etag_valid(value:string):bool {`
- `function hdi_etag_opaque` — `function hdi_etag_opaque(value:String):String {`
- `function hdi_etag_is_weak` — `function hdi_etag_is_weak(value:String):bool {`
- `function hd_etag_weak_equals` — `function hd_etag_weak_equals(a:string,b:string):bool {`
- `function hd_etag_strong_equals` — `function hd_etag_strong_equals(a:string,b:string) :bool {`
- `class HttpConditional` — `class HttpConditional {`
- `function hd_conditional_status` — `function hd_conditional_status(headers:PyHeaders, etag:string,method:string):HttpConditional {`
- `function hdi_etag_list_matches` — `function hdi_etag_list_matches(value:String, etag:string,strong:bool):bool {`
- `function hd_if_range_matches` — `function hd_if_range_matches(value:string,etag:string, last_modified:string):bool {`

## Methods

- `clone():HttpCookie`
- `is_expired(now:long long):bool`
- `pair_text():String`
- `length():long long`
- `store(cookie:HttpCookie, now:long long):bool`
- `store_from_headers( headers:PyHeaders,host:string,path:string, now:long long):long long`
- `purge_expired(now:long long) :long long`
- `cookie_header(host:string, path:string,secure:bool,now:long long) :String`
- `length():long long`
- `proceed():bool`
