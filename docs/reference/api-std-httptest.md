# `std/httptest.nx`

Import: `import "std/httptest.nx";` (or the `std:` form where documented in STDLIB.md/NUI.md/WEB.md).

Declarations: 14 top-level, 11 methods.

- `function httptest_new_request` — `function httptest_new_request(method:string,target:string, body:String):WebContext {`
- `function httptest_new_request_text` — `function httptest_new_request_text(method:string, target:string,body:string):WebContext {`
- `class HttptestResult` — `class HttptestResult {`
- `function httptest_result` — `function httptest_result(ctx:WebContext):HttptestResult {`
- `class HttptestRecorder` — `class HttptestRecorder<T> {`
- `function httptest_box_server` — `function httptest_box_server<T>(app:T):Option<WebServer<T>> {`
- `function httptest_expect_status` — `function httptest_expect_status(t:TestT,ctx:HttptestResult, expected:long long):bool {`
- `function httptest_expect_body_contains` — `function httptest_expect_body_contains(t:TestT,ctx:HttptestResult, needle:string):bool {`
- `function httptest_expect_header` — `function httptest_expect_header(t:TestT,ctx:HttptestResult, name:string,expected:string):bool {`
- `class HttptestServer` — `class HttptestServer {`
- `function httptest_box_handle` — `function httptest_box_handle( handle:ThreadJobHandle):Option<ThreadJobHandle> {`
- `closure once HttptestJob` — `closure once HttptestJob():long long;`
- `function httptest_spawn` — `function httptest_spawn(job:HttptestJob ):Result<ThreadJobHandle,int> {`
- `function httptest_new_server` — `function httptest_new_server<T>(app:T ):Result<HttptestServer,int> {`

## Methods

- `header(name:string):Option<String>`
- `serve(ctx:WebContext):WebContext`
- `get(target:string):WebContext`
- `post(target:string, body:string):WebContext`
- `serve_result(ctx:WebContext ):HttptestResult`
- `get_result(target:string ):HttptestResult`
- `post_result(target:string,body:string ):HttptestResult`
- `url():String`
- `get(path:string ):Result<PyHttpResponse,int>`
- `request(method:string,path:string, body:String,headers:PyHeaders ):Result<PyHttpResponse,int>`
- `close():void`
