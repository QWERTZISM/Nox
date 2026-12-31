# `std/web/server.nx`

Import: `import "std/web/server.nx";` (or the `std:` form where documented in STDLIB.md/NUI.md/WEB.md).

Declarations: 27 top-level, 1 methods.

- `function web_trim_clean_pages` — `function web_trim_clean_pages():long long {`
- `class WebServerConfig` — `class WebServerConfig {`
- `class WebConn` — `class WebConn {`
- `function web_now_ms` — `function web_now_ms():long long {`
- `class WebServer` — `class WebServer<T> {`
- `function date_text` — `public function date_text():string {`
- `function dispatch` — `public function dispatch(ctx:WebContext):WebContext {`
- `function dispatch_count` — `public function dispatch_count(ctx:WebContext):WebContext {`
- `function dispatch_chain` — `public function dispatch_chain(ctx:WebContext, index:long long):WebContext {`
- `function dispatch_inner` — `public function dispatch_inner(ctx:WebContext):WebContext {`
- `function dispatch_pprof` — `public function dispatch_pprof(ctx:WebContext):WebContext {`
- `function dispatch_routes` — `public function dispatch_routes(ctx:WebContext, started:long long):WebContext {`
- `function dispatch_log` — `public function dispatch_log(ctx:WebContext, started:long long):WebContext {`
- `function serve_static` — `public function serve_static(ctx:WebContext):WebContext {`
- `function serve` — `public function serve():long long {`
- `function accept_all` — `public function accept_all(listener:PySocket):PySocket {`
- `function conn_close` — `public function conn_close(fd:long long):void {`
- `function conn_event` — `public function conn_event(fd:long long, mask:long long):void {`
- `function conn_finish` — `public function conn_finish(fd:long long, result:Option<WebConn>):void {`
- `function conn_keep` — `public function conn_keep(fd:long long, result:Option<WebConn>):void {`
- `function flush` — `public function flush(conn:WebConn):Option<WebConn> {`
- `function readable` — `public function readable(conn:WebConn):Option<WebConn> {`
- `function reap` — `public function reap():void {`
- `function reap_one` — `public function reap_one(conn:WebConn,fd:long long, now:long long):void {`
- `function ws_upgrade` — `public function ws_upgrade(conn:WebConn, ctx:WebContext):Option<WebConn> {`
- `function ws_readable` — `public function ws_readable(conn:WebConn):Option<WebConn> {`
- `function web_ws_frame` — `function web_ws_frame(opcode:long long,payload:String):String {`

## Methods

- `begin_request(header_timeout:long long, read_timeout:long long):void`
