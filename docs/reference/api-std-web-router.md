# `std/web/router.nx`

Import: `import "std/web/router.nx";` (or the `std:` form where documented in STDLIB.md/NUI.md/WEB.md).

Declarations: 3 top-level, 10 methods.

- `class WebRoute` — `class WebRoute {`
- `function web_split_path` — `function web_split_path(path:string):Vector<string> {`
- `class WebApp` — `class WebApp {`

## Methods

- `clone():WebRoute`
- `route(method:string,pattern:string, handler_id:long long):void`
- `get(pattern:string,handler_id:long long):void`
- `post(pattern:string,handler_id:long long):void`
- `put(pattern:string,handler_id:long long):void`
- `delete_route(pattern:string, handler_id:long long):void`
- `patch(pattern:string,handler_id:long long):void`
- `match(ctx:WebContext):WebContext`
- `use(middleware_id:long long):void`
- `rate_allowed(key:string):bool`
