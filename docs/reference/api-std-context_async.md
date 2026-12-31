# `std/context_async.nx`

Import: `import "std/context_async.nx";` (or the `std:` form where documented in STDLIB.md/NUI.md/WEB.md).

Declarations: 10 top-level, 0 methods.

- `function spawn_ctx` — `function spawn_ctx(runtime:AsyncRuntime,ctx:Context, job:AsyncJob):AsyncTask {`
- `function spawn_result_ctx` — `function spawn_result_ctx(runtime:AsyncRuntime,ctx:Context, job:AsyncJobResult):AsyncTask {`
- `function spawn_inheriting` — `function spawn_inheriting(runtime:AsyncRuntime, job:AsyncJob):AsyncTask {`
- `function context_done_channel` — `function context_done_channel(runtime:AsyncRuntime, ctx:Context):AsyncChannel<long long> {`
- `function async_sleep_ctx` — `function async_sleep_ctx(ctx:Context,ms:long long):int {`
- `function chan_send_ctx` — `function chan_send_ctx<T>(ctx:Context, channel:AsyncChannel<T>,value:T):int {`
- `function chan_recv_ctx` — `function chan_recv_ctx<T>(ctx:Context, channel:AsyncChannel<T>):Result<T,int> {`
- `function select_ctx` — `function select_ctx<T:Send>(ctx:Context, channels:Vector<AsyncChannel<T>>):AsyncSelect<T> {`
- `function select_ctx_set` — `function select_ctx_set<T:Send>(ctx:Context, set:AsyncSelectSet<T>):AsyncSelect<T> { while true {`
- `function select_send_ctx_set` — `function select_send_ctx_set<T:Send>(ctx:Context, set:AsyncSendSelectSet<T>,value:T) :AsyncSendSelect<T> { if ctx.is_done() { let boxed=Option<T>(); boxed.replace(move value);`
