# Context and structured concurrency (0.92)

## The problem

A request handler calls a database, an HTTP client and
three background tasks. The client disconnects, or the
deadline passes, and every one of those calls keeps
working on a result nobody will read. Go solves this by
passing a `context.Context` down every call chain: it
carries cancellation, a deadline, and request-scoped
values. Nox 0.92 has the same shape in `std/context.nx`.

## Why this feature exists

Cancellation must propagate: cancel a parent and every
descendant observes it, with the first cancel reason kept
as the cause. Values (request id, tenant) travel with the
context instead of through globals. Structured tasks
(errgroup) return the first error and cancel siblings, so
parallel work has one owner and one result.

## What breaks without it

Timeouts become per-call guesses that do not compose,
background tasks outlive the request that spawned them,
and shared state grows ad-hoc locks. `WaitGroup`, `Once`,
`Pool` and `SyncMap` (`std/sync_go.nx`) cover the common
coordination shapes with checked `Send`/`Sync` handles.

## Try it

```Nox
import "std/context.nx";
let pair=context_with_timeout(context_background(),250);
let ctx=context_with_value(pair.ctx.clone(),
                           "request_id","r-42");
let won=pair.cancel.cancel_cause("client gone");
print(ctx.is_done(),ctx.err());
let cause=ctx.cause();
print(cause.to_string());
context_clear_current();
```

```output
true 1
client gone
```

`err()` is 0 live, 1 cancelled, 2 deadline exceeded.
Children see a parent's cancellation and values;
cancelling a child never touches the parent.
`context_without_cancel` keeps values but drops
cancellation. Values are typed `string`/`long long`
(prefix keys with your package name).

Through the stack: `std/context_async.nx` runs fibers
with an ambient context (`spawn_ctx`, per-task
`context_current()`), a Done channel, and ctx-aware
channel/select/sleep. Web handlers get `ctx.ctx()` per
dispatch (deadline from `app.request_timeout_ms`,
middleware values via `ctx.set_ctx_value`, cancelled on
return). Clients take ctx forms (`request_ctx`,
`command_ctx`, `query_ctx`; err 1004 cancelled, 1005
deadline). `std/errgroup.nx` runs structured tasks on
fibers or OS threads with first-error cancellation.
Build with `--race` for ThreadSanitizer reports
(`tools/race_report.py`, limits in `RACE.md`).

## Exercise

Spawn two errgroup tasks: one sleeps 50 ms and returns 0,
the other returns 7 immediately. Print `wait()` and the
group context cause; then make the slow task check
`ctx.is_done()` after sleeping and print what it sees.

## Common mistake

Keeping the `CancelFunc` and the `Context` together and
handing both to workers: workers should receive only the
context, so only the owner can cancel. The other classic
is pooling a DB/HTTP client after a context error — a late
reply may still arrive, so discard it instead.
