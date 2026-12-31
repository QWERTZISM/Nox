# `std/web/http_depth.nx`

Import: `import "std/web/http_depth.nx";` (or the `std:` form where documented in STDLIB.md/NUI.md/WEB.md).

Declarations: 10 top-level, 6 methods.

- `class HttpsResponse` — `class HttpsResponse {`
- `function https_dummy_socket` — `function https_dummy_socket():PySocket {`
- `function https_h2_connection` — `function https_h2_connection(tls:PyTlsSocket,is_server:bool) :H2Connection {`
- `function https_client_context` — `function https_client_context(cafile:string) :Result<PySslContext,int> {`
- `class HttpsClient` — `class HttpsClient {`
- `function https_connect` — `function https_connect(host:string,port:long long, timeout_ms:long long,cafile:string, protocols:string) :Result<HttpsClient,int> {`
- `function h2_connect_tls` — `function h2_connect_tls(host:string,port:long long, timeout_ms:long long,cafile:string) :Result<H2Connection,int> {`
- `class HttpsServer` — `class HttpsServer<T> {`
- `class HttpsReadResult` — `class HttpsReadResult {`
- `function web_serve_tls` — `function web_serve_tls<T>(app:T,config:WebServerConfig, certfile:string,keyfile:string, max_connections:long long):long long {`

## Methods

- `protocol():String`
- `close():void`
- `get(path:string) :Result<HttpsResponse,int>`
- `post(path:string,body:String) :Result<HttpsResponse,int>`
- `request(method:string,path:string, body:String) :Result<HttpsResponse,int>`
- `serve(max_connections:long long):long long`
