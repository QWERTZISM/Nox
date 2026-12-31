# `std/grpc_depth.nx`

Import: `import "std/grpc_depth.nx";` (or the `std:` form where documented in STDLIB.md/NUI.md/WEB.md).

Declarations: 46 top-level, 21 methods.

- `function gd_err_name` — `function gd_err_name(code:long long):string {`
- `function gdi_lower_byte` — `function gdi_lower_byte(b:long long):long long {`
- `function gdi_ieq` — `function gdi_ieq(a:String,b:string):bool {`
- `function gdi_starts_with` — `function gdi_starts_with(a:String,prefix:string):bool {`
- `function gdi_ends_with` — `function gdi_ends_with(a:String,suffix:string):bool {`
- `function gd_metadata_key_valid` — `function gd_metadata_key_valid(key:String):bool {`
- `function gd_metadata_is_bin` — `function gd_metadata_is_bin(key:String):bool {`
- `function gd_metadata_value_valid` — `function gd_metadata_value_valid(key:String, value:String):bool {`
- `function gdi_protocol_metadata_key` — `function gdi_protocol_metadata_key(key:String):bool {`
- `function gd_validate_metadata` — `function gd_validate_metadata(headers:H2HeaderList, allow_grpc_prefix:bool) :Result<long long,int> {`
- `function gd_metadata_get_all` — `function gd_metadata_get_all(headers:H2HeaderList, key:string):Vector<String> {`
- `function gd_metadata_joined` — `function gd_metadata_joined(headers:H2HeaderList, key:string):String {`
- `function gd_bin_encode` — `function gd_bin_encode(value:String):String {`
- `function gd_bin_decode` — `function gd_bin_decode(text:String) :Result<String,int> {`
- `function gd_percent_decode_strict` — `function gd_percent_decode_strict(text:String) :Result<String,int> {`
- `function gd_parse_status_text` — `function gd_parse_status_text(text:String) :Result<long long,int> {`
- `class GdStatus` — `class GdStatus {`
- `function gdi_count_header` — `function gdi_count_header(headers:H2HeaderList, key:string):long long {`
- `function gd_resolve_status` — `function gd_resolve_status(headers:H2HeaderList, trailers:H2HeaderList) :Result<GdStatus,int> {`
- `function gd_status_from_http` — `function gd_status_from_http(http_status:long long) :long long {`
- `function gd_http_from_status` — `function gd_http_from_status(code:long long):long long {`
- `function gd_content_type_valid` — `function gd_content_type_valid(value:String):bool {`
- `class GdMethodPath` — `class GdMethodPath {`
- `function gdi_ident_valid` — `function gdi_ident_valid(text:String, allow_dots:bool):bool {`
- `function gd_parse_method_path` — `function gd_parse_method_path(path:String) :Result<GdMethodPath,int> {`
- `function gd_parse_timeout_ns` — `function gd_parse_timeout_ns(text:String) :Result<long long,int> {`
- `function gdi_digit_count` — `function gdi_digit_count(value:long long):long long {`
- `function gd_timeout_header_ns` — `function gd_timeout_header_ns(nanos:long long):String {`
- `class GdDeadline` — `class GdDeadline {`
- `class GdFrame` — `class GdFrame {`
- `function gd_frame_encode` — `function gd_frame_encode(payload:String, compressed:bool):String {`
- `function gd_parse_frames` — `function gd_parse_frames(data:String, max_message:long long,max_count:long long) :Result<Vector<GdFrame>,int> {`
- `function gd_require_identity` — `function gd_require_identity(frames:Vector<GdFrame>, encoding:String):Result<long long,int> {`
- `function gd_encoding_supported` — `function gd_encoding_supported(name:String):bool {`
- `class GdFrameParser` — `class GdFrameParser {`
- `class GdRetryPolicy` — `class GdRetryPolicy {`
- `function gd_health_unknown` — `function gd_health_unknown():long long {return 0;}`
- `function gd_health_serving` — `function gd_health_serving():long long {return 1;}`
- `function gd_health_not_serving` — `function gd_health_not_serving():long long {return 2;}`
- `function gd_health_service_unknown` — `function gd_health_service_unknown():long long {`
- `function gd_health_status_name` — `function gd_health_status_name(code:long long):string {`
- `function gd_health_check_request` — `function gd_health_check_request(service:String) :String {`
- `function gd_health_parse_request` — `function gd_health_parse_request(data:String) :Result<String,int> {`
- `function gd_health_check_response` — `function gd_health_check_response(status:long long) :String {`
- `function gd_health_parse_response` — `function gd_health_parse_response(data:String) :Result<long long,int> {`
- `class GdStatusDetails` — `class GdStatusDetails {`

## Methods

- `clone():GdStatus`
- `clone():GdMethodPath`
- `full_service():String`
- `after(now_ns:long long, timeout_ns:long long):GdDeadline`
- `remaining_ns( now_ns:long long):long long`
- `expired( now_ns:long long):bool`
- `min_with( other:GdDeadline):GdDeadline`
- `clone():GdFrame`
- `feed(data:String):void`
- `next():Option<GdFrame>`
- `finish():Result<long long,int>`
- `clone():GdRetryPolicy`
- `valid():bool`
- `is_retryable( code:long long):bool`
- `backoff_ms( retry_index:long long, seed:long long):long long`
- `schedule_ms(seed:long long) :Vector<long long>`
- `clone():GdStatusDetails`
- `encode():Result<String,int>`
- `decode(data:String) :Result<GdStatusDetails,int>`
- `trailer_value() :Result<String,int>`
- `from_trailer_value( text:String):Result<GdStatusDetails,int>`
