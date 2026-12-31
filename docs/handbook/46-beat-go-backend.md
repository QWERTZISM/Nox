# Beat-Go backend: recycle, supervisor, SSE, hot path

## The problem

The same-contract backend bench (one API implemented in
Nox `std/web`, Go `net/http` and PHP nginx+FPM, 64
keep-alive clients) found three defects and a speed gap.
Worker recycling dropped up to 0.23% of keep-alive
connections. Supervisor shutdown at workers>=3 skipped
workers and waited out timeouts. SSE ran at a third of
Go because every finite event batch forced a fresh TCP
connection. And the request hot path re-split route
patterns, re-lowered header names and re-parsed JSON
children on every request.

## Why this feature exists

0.111 fixes the defects and spends the 0.110 profiler on
the hot path. The supervisor drains children into a
fresh vector so every worker is visited exactly once. A
recycling worker staggers its threshold by pid, signals
the supervisor to spawn its replacement before draining,
keeps accepting through a grace window, drains the
accept backlog, and marks draining responses
`Connection: close` — zero dropped connections in the
regression fixture and the full bench. SSE batches frame
with `Content-Length` and keep the connection alive.
Route segments are precomputed at registration, header
lookup compares ASCII case-insensitively without
allocating, JSON children are copyable canonical text
with O(1) access, and dispatch with observability off
skips span and config clones.

```Nox
// docs:check-only
import "std:web/web";
class Api extends WebApp {
    public constructor() {super();}
    public override function handle_route(ctx:WebContext):WebContext {
        if ctx.route_id==0 {ctx.text(200,"ok");}
        else {ctx.json_error(404,"not found");}
        return move ctx;
    }
    public override function handle_sse(ctx:WebContext):WebContext {
        ctx.sse_send("tick","1");
        ctx.sse_send("tick","2");
        return move ctx;
    }
}
let app=Api();
app.get("/health",0);
app.get("/events",1);
let config=WebServerConfig();
config.port=8080;
config.workers=4;
config.reuseport=true;
let code=web_serve_supervised<Api>(move app,move config);
set_exit_code((int)code);
```


## What breaks without it

Without the handoff, recycling is a connection lottery:
clients see resets exactly when the server is busiest.
Without the supervisor fix, deploys at workers>=3 hang
for tens of seconds. Without SSE framing, event batches
pay a TCP handshake each. The measured verdict is
honest, not total: SSE reaches parity with Go and
template, rate-limit, WebSocket and DB-create run ahead,
while health, JWT verify, upload and jobs enqueue still
trail Go on the shared bench box.

## Exercise

Run the bench app shape with `workers=4` and a small
`max_requests_per_worker`, drive it with 64 keep-alive
clients, and count transport errors: the target is zero
while workers visibly recycle. Then profile the health
route with `NIX_PROFILE=cpu,heap` and compare allocation
counts before and after.

## Common mistake

Claiming "faster than Go" from the scenarios that win.
The bench table is per-scenario, load-labelled, and
includes the losses; JWT verification (pure-Nox SHA-256)
and jobs enqueue (SQLite write contention) remain the
known gaps. A second mistake is expecting long-lived SSE
streaming: `handle_sse` queues a finite batch, and 0.111
frames that batch efficiently — it does not add a
streaming loop.
