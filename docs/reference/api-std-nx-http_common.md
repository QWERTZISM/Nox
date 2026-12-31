# `std/nx/http_common.nx`

Import: `import "std/nx/http_common.nx";` (or the `std:` form where documented in STDLIB.md/NUI.md/WEB.md).

Declarations: 8 top-level, 20 methods.

- `class PyHttpResponse` — `class PyHttpResponse {`
- `class PyHttpRequest` — `class PyHttpRequest {`
- `class PyHttpHead` — `class PyHttpHead {`
- `class PyHttpConnection` — `class PyHttpConnection {`
- `function pyi2_http_is_chunked` — `function pyi2_http_is_chunked(headers:PyHeaders):bool {`
- `function pyi2_http_keep_alive` — `function pyi2_http_keep_alive(version:string,headers:PyHeaders):bool {`
- `function pyi2_http_reason` — `function pyi2_http_reason(status:long long):string {`
- `function pyi2_http_date` — `function pyi2_http_date(epoch:long long):String {`

## Methods

- `text():String`
- `header(name:string):Option<String>`
- `is_success():bool`
- `path():String`
- `query():String`
- `header(name:string):Option<String>`
- `from_socket(sock:PySocket):PyHttpConnection`
- `from_tls(sock:PyTlsSocket):PyHttpConnection`
- `is_tls():bool`
- `take_plain():Option<PySocket>`
- `take_tls():Option<PyTlsSocket>`
- `is_open():bool`
- `close():void`
- `set_timeout_ms(ms:long long) :Result<long long,int>`
- `sendall(data:String):Result<long long,int>`
- `recv_line(limit:long long):Result<String,int>`
- `recv_exactly(n:long long):Result<String,int>`
- `recv_some(max:long long):Result<String,int>`
- `read_head():Result<PyHttpHead,int>`
- `read_body(headers:PyHeaders,eof_body:bool):Result<String,int>`
