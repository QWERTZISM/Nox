# `std/nx/http_client.nx`

Import: `import "std/nx/http_client.nx";` (or the `std:` form where documented in STDLIB.md/NUI.md/WEB.md).

Declarations: 4 top-level, 11 methods.

- `class PyHTTPConnection` — `class PyHTTPConnection {`
- `function pyi2_split_netloc` — `function pyi2_split_netloc(netloc:string,default_port:long long):PySockAddr {`
- `function http_client_request` — `function http_client_request(method:string,url:string,body:String, headers:PyHeaders, timeout_ms:long long):Result<PyHttpResponse,int> {`
- `function http_client_get` — `function http_client_get(url:string,timeout_ms:long long):Result<PyHttpResponse,int> {`

## Methods

- `http(host:string,port:long long,timeout_ms:long long):PyHTTPConnection`
- `https(host:string,port:long long,timeout_ms:long long):PyHTTPConnection`
- `set_context(context:PySslContext):void`
- `is_connected():bool`
- `close():void`
- `connect():Result<long long,int>`
- `request(method:string,path:string,body:String, headers:PyHeaders):Result<PyHttpResponse,int>`
- `request_ctx(ctx:Context,method:string, path:string,body:String,headers:PyHeaders ):Result<PyHttpResponse,int>`
- `request_chunked(method:string,path:string,body:String, headers:PyHeaders):Result<PyHttpResponse,int>`
- `get(path:string):Result<PyHttpResponse,int>`
- `post(path:string,body:String,content_type:string):Result<PyHttpResponse,int>`
