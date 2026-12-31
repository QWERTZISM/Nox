# Web API

## The problem
Backend services answer HTTP requests with JSON.

## Why this feature exists
std/web: epoll reactor + supervisor; a handler trap kills only its worker.

## What breaks without it
A single-process server dies on the first bad request.

![diagram](../assets/14-web-api.svg)

## Try it
```Nox
// docs:check-only
import "std:web/web";
class Api extends WebApp {
    public constructor() {super();}
    public override function handle_route(ctx:WebContext):WebContext {
        let value=json_object();
        value.put(String.from("ok"),json_bool(true));
        ctx.json(200,move value);
        return move ctx;
    }
}
function main():void {
    let app=Api();
    app.get("/health",0);
    let config=WebServerConfig();
    config.port=8080;
    web_serve_supervised<Api>(move app,move config);
}
```
```output
(server; checked, not run)
```

## Exercise
Print the health route path.

<details><summary>Solution</summary>

```Nox
print("/health");
```
```output
/health
```
</details>

## Common mistake
Forgetting move app/config: server takes ownership.

```nix-bad
web_serve_supervised<Api>(app,config);
```
Compiler says (exact wording may include file/line): `error: move required (shape)`

Next: see [handbook index](index.md).
