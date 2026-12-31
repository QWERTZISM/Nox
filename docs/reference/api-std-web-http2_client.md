# `std/web/http2_client.nx`

Internal client layer of the HTTP/2 module,
split from `std/web/http2.nx` in 0.85. Import the
facade instead: `import "std/web/http2.nx";`. The
public declarations are also documented on the
[http2 reference page](api-std-web-http2.md).

Import: `import "std/web/http2_client.nx";` (or the `std:` form where documented in STDLIB.md/NUI.md/WEB.md).

Declarations: 4 top-level, 11 methods.

- `class H2Connection` — `class H2Connection extends H2ConnectionFrames {`
- `function h2_connect` — `function h2_connect(host:string,port:long long, timeout_ms:long long) :Result<H2Connection,int> {`
- `function h2_listen` — `function h2_listen(host:string,port:long long) :Result<PySocket,int> {`
- `class H2Server` — `class H2Server<T> {`

## Methods

- `send_headers(stream_id:long long, headers:H2HeaderList, end_stream:bool) :Result<long long,int>`
- `queue_data(stream_id:long long, data:String,end_stream:bool) :Result<long long,int>`
- `send_trailers(stream_id:long long, trailers:H2HeaderList) :Result<long long,int>`
- `flush_all():Result<long long,int>`
- `flush_stream(stream_id:long long) :Result<long long,int>`
- `respond(stream_id:long long, response:H2Response, head_only:bool):long long`
- `open_stream(headers:H2HeaderList, body:String,end_stream:bool) :Result<long long,int>`
- `collect(stream_id:long long) :Result<H2Stream,int>`
- `request(headers:H2HeaderList,body:String) :Result<H2Stream,int>`
- `serve_connection(conn:H2Connection, max_requests:long long) :long long`
- `serve(host:string,port:long long, max_connections:long long, max_requests_per_conn:long long) :long long`
