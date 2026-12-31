# `std/web/http2_connection.nx`

Internal connection layer of the HTTP/2 module,
split from `std/web/http2.nx` in 0.85. Import the
facade instead: `import "std/web/http2.nx";`. The
public declarations are also documented on the
[http2 reference page](api-std-web-http2.md).

Import: `import "std/web/http2_connection.nx";` (or the `std:` form where documented in STDLIB.md/NUI.md/WEB.md).

Declarations: 1 top-level, 25 methods.

- `class H2ConnectionCore` — `abstract class H2ConnectionCore {`

## Methods

- `attach_tls(tls:PyTlsSocket):void`
- `is_tls():bool`
- `set_timeout_ms(ms:long long) :Result<long long,int>`
- `close():void`
- `send_raw(data:String) :Result<long long,int>`
- `send_frame(frame_type:long long, flags:long long, stream_id:long long, payload:String) :Result<long long,int>`
- `send_settings():Result<long long,int>`
- `send_goaway(code:long long,debug:string) :Result<long long,int>`
- `send_rst(stream_id:long long, code:long long) :Result<long long,int>`
- `send_ping(data:String) :Result<long long,int>`
- `send_window_update(stream_id:long long, increment:long long) :Result<long long,int>`
- `find_index(stream_id:long long) :long long`
- `stream_state(stream_id:long long) :long long`
- `stream_send_window( stream_id:long long):long long`
- `stream_pending(stream_id:long long) :long long`
- `completed_count():long long`
- `take_completed(stream_id:long long) :Option<H2Stream>`
- `take_any_completed():Option<H2Stream>`
- `was_reset(stream_id:long long) :long long`
- `open_peer_streams():long long`
- `client_handshake() :Result<long long,int>`
- `server_handshake() :Result<long long,int>`
- `pump_once():Result<long long,int>`
- `flush_all():Result<long long,int>`
- `flush_stream(stream_id:long long) :Result<long long,int>`
