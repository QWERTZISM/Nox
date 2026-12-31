# `std/web/http2_types.nx`

Internal types layer of the HTTP/2 module,
split from `std/web/http2.nx` in 0.85. Import the
facade instead: `import "std/web/http2.nx";`. The
public declarations are also documented on the
[http2 reference page](api-std-web-http2.md).

Import: `import "std/web/http2_types.nx";` (or the `std:` form where documented in STDLIB.md/NUI.md/WEB.md).

Declarations: 35 top-level, 8 methods.

- `function h2_frame_data` — `function h2_frame_data():long long {return 0;}`
- `function h2_frame_headers` — `function h2_frame_headers():long long {return 1;}`
- `function h2_frame_priority` — `function h2_frame_priority():long long {return 2;}`
- `function h2_frame_rst` — `function h2_frame_rst():long long {return 3;}`
- `function h2_frame_settings` — `function h2_frame_settings():long long {return 4;}`
- `function h2_frame_push` — `function h2_frame_push():long long {return 5;}`
- `function h2_frame_ping` — `function h2_frame_ping():long long {return 6;}`
- `function h2_frame_goaway` — `function h2_frame_goaway():long long {return 7;}`
- `function h2_frame_window` — `function h2_frame_window():long long {return 8;}`
- `function h2_frame_continuation` — `function h2_frame_continuation():long long {return 9;}`
- `function h2_err_no_error` — `function h2_err_no_error():long long {return 0;}`
- `function h2_err_protocol` — `function h2_err_protocol():long long {return 1;}`
- `function h2_err_internal` — `function h2_err_internal():long long {return 2;}`
- `function h2_err_flow` — `function h2_err_flow():long long {return 3;}`
- `function h2_err_settings_timeout` — `function h2_err_settings_timeout():long long {return 4;}`
- `function h2_err_stream_closed` — `function h2_err_stream_closed():long long {return 5;}`
- `function h2_err_frame_size` — `function h2_err_frame_size():long long {return 6;}`
- `function h2_err_refused` — `function h2_err_refused():long long {return 7;}`
- `function h2_err_cancel` — `function h2_err_cancel():long long {return 8;}`
- `function h2_err_compression` — `function h2_err_compression():long long {return 9;}`
- `function h2_err_connect` — `function h2_err_connect():long long {return 10;}`
- `function h2_err_enhance_calm` — `function h2_err_enhance_calm():long long {return 11;}`
- `function h2_err_inadequate_security` — `function h2_err_inadequate_security():long long {return 12;}`
- `function h2_err_http11_required` — `function h2_err_http11_required():long long {return 13;}`
- `function h2_error_name` — `function h2_error_name(code:long long):string {`
- `function h2_encode_frame` — `function h2_encode_frame(frame_type:long long,flags:long long, stream_id:long long, payload:String):String {`
- `function h2_u32be` — `function h2_u32be(data:String,at:long long):long long {`
- `function h2_u32be_bytes` — `function h2_u32be_bytes(value:long long):String {`
- `function h2_parse_uint` — `function h2_parse_uint(text:String):long long {`
- `function h2_uint_text` — `function h2_uint_text(value:long long):String {`
- `class H2Stream` — `class H2Stream {`
- `class H2Request` — `class H2Request {`
- `class H2Response` — `class H2Response {`
- `class H2Handler` — `class H2Handler {`
- `function h2_validate_headers` — `function h2_validate_headers(headers:H2HeaderList, kind:long long):long long {`

## Methods

- `clone():H2Stream`
- `status():long long`
- `method():String`
- `path():String`
- `authority():String`
- `header(name:string):String`
- `text(status:long long, body:string):H2Response`
- `add_chunk(chunk:String):void`
