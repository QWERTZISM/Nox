# `std/nx/http_server.nx`

Import: `import "std/nx/http_server.nx";` (or the `std:` form where documented in STDLIB.md/NUI.md/WEB.md).

Declarations: 6 top-level, 15 methods.

- `class PyHttpServerConnection` — `class PyHttpServerConnection {`
- `class PyHttpServer` — `class PyHttpServer {`
- `function http_server_bind` — `function http_server_bind(host:string,port:long long):Result<PyHttpServer,int> {`
- `function http_server_bind_timeout` — `function http_server_bind_timeout(host:string,port:long long, timeout_ms:long long):Result<PyHttpServer,int> {`
- `function pyi2_content_type` — `function pyi2_content_type(path:string):string {`
- `function http_server_serve_file` — `function http_server_serve_file(conn:PyHttpServerConnection, request:PyHttpRequest, root:string):Result<long long,int> {`

## Methods

- `keep_alive():bool`
- `is_tls():bool`
- `close():void`
- `read_request():Result<PyHttpRequest,int>`
- `send_response_full(status:long long,headers:PyHeaders, body:String):Result<long long,int>`
- `send_response(status:long long,content_type:string, body:String):Result<long long,int>`
- `send_error(status:long long):Result<long long,int>`
- `send_chunked_head(status:long long, headers:PyHeaders):Result<long long,int>`
- `send_chunk(data:String):Result<long long,int>`
- `finish_chunks():Result<long long,int>`
- `port():Result<long long,int>`
- `settimeout_ms(ms:long long):Result<long long,int>`
- `close():void`
- `accept_connection():Result<PyHttpServerConnection,int>`
- `accept_tls_connection(context:PySslContext):Result<PyHttpServerConnection,int>`
