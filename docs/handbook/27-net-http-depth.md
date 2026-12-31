# Net/http depth: TLS ALPN, timeouts, middleware, pprof

## The problem
A Go `net/http` service gets HTTP/2 over TLS, server
timeouts, graceful shutdown, middleware wrapping and pprof
endpoints from the standard library. A backend framework
missing any of those forces a proxy or hand-rolled code in
front of every service.

## Why this feature exists
0.91 closes that gap in `std/web`: ALPN negotiation in the
ssl seam, `std:web/http_depth` serving h2 and HTTP/1.1
fallback through one `WebApp`, Go-shaped timeout fields on
`WebServerConfig`, draining shutdown, an id-based
middleware chain, and opt-in `/debug/pprof/` endpoints.
HTTP/3/QUIC is assessed in HTTP3.md and not claimed (Go's
standard library does not ship it either).

## What breaks without it
Slowloris clients hold connections forever, deploys cut
in-flight responses, browsers cannot use HTTP/2, and a
misbehaving service has no runtime dump to inspect.

## Try it
```Nox
// docs:check-only
import "std:web/http_depth";
class Api extends WebApp {
    public constructor() {super();}
    public override function handle_middleware_before(
            ctx:WebContext,id:long long):WebContext {
        ctx.response_headers.set("X-Mw","1");
        return move ctx;
    }
    public override function handle_route(ctx:WebContext):WebContext {
        ctx.text(200,ctx.protocol.to_string());
        return move ctx;
    }
}
function main():void {
    let app=Api();
    app.get("/health",0);
    app.use(1);
    app.pprof_enabled=true;
    let config=WebServerConfig();
    config.port=8443;
    config.read_header_timeout_ms=5000;
    config.write_timeout_ms=10000;
    config.shutdown_timeout_ms=5000;
    web_serve_tls<Api>(move app,move config,
                       "cert.pem","key.pem",0);
}
```
```output
(server; checked, not run)
```

## Exercise
Print the ALPN list the server offers by default.

<details><summary>Solution</summary>

```Nox
print("h2,http/1.1");
```
```output
h2,http/1.1
```
</details>

## Common mistake
Enabling pprof and exposing it publicly: it is opt-in
(`app.pprof_enabled`) for a reason. Keep it behind the
auth token or middleware, like Go deployments do.

Next: see [handbook index](index.md).
