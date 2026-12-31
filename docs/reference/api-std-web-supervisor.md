# `std/web/supervisor.nx`

Import: `import "std/web/supervisor.nx";` (or the `std:` form where documented in STDLIB.md/NUI.md/WEB.md).

Declarations: 7 top-level, 0 methods.

- `function web_serve_worker` — `function web_serve_worker<T>(app:T, config:WebServerConfig):long long {`
- `function web_is_worker` — `function web_is_worker():bool {`
- `function web_serve_supervised` — `function web_serve_supervised<T>(app:T, config:WebServerConfig):long long {`
- `function web_consume_child` — `function web_consume_child(child:PyPopen):void {`
- `function web_spawn_worker` — `function web_spawn_worker():Result<PyPopen,int> {`
- `function web_spawn_supervised_worker` — `function web_spawn_supervised_worker():Result<PyPopen,int> {`
- `function web_spawn_worker_env` — `function web_spawn_worker_env( supervised:bool):Result<PyPopen,int> {`
