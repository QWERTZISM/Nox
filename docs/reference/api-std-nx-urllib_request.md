# `std/nx/urllib_request.nx`

Import: `import "std/nx/urllib_request.nx";` (or the `std:` form where documented in STDLIB.md/NUI.md/WEB.md).

Declarations: 10 top-level, 2 methods.

- `class PyRequest` — `class PyRequest {`
- `function urllib_request_request` — `function urllib_request_request(url:string):PyRequest {`
- `function urllib_request_request_data` — `function urllib_request_request_data(url:string,data:String, content_type:string):PyRequest {`
- `function pyi2_is_redirect` — `function pyi2_is_redirect(status:long long):bool {`
- `function urllib_request_urlopen_request` — `function urllib_request_urlopen_request(request:PyRequest, timeout_ms:long long):Result<PyHttpResponse,int> {`
- `function pyi2_urlopen_hop` — `function pyi2_urlopen_hop(current:PyRequest,timeout_ms:long long, hop:long long):Result<PyHttpResponse,int> {`
- `function urllib_request_urlopen` — `function urllib_request_urlopen(url:string,timeout_ms:long long):Result<PyHttpResponse,int> {`
- `function urllib_request_get` — `function urllib_request_get(url:string,timeout_ms:long long):Result<PyHttpResponse,int> {`
- `function urllib_request_post` — `function urllib_request_post(url:string,data:String,content_type:string, timeout_ms:long long):Result<PyHttpResponse,int> {`
- `function urllib_request_post_form` — `function urllib_request_post_form(url:string, pairs:Vector<Vector<String>>, timeout_ms:long long):Result<PyHttpResponse,int> {`

## Methods

- `clone():PyRequest`
- `add_header(name:string,value:string):void`
