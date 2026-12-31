# `std/errgroup.nx`

Import: `import "std/errgroup.nx";` (or the `std:` form where documented in STDLIB.md/NUI.md/WEB.md).

Declarations: 6 top-level, 20 methods.

- `closure once send ErrJob` — `closure once send ErrJob():long long;`
- `closure once send ErrJobCtx` — `closure once send ErrJobCtx(ctx:Context):long long;`
- `function errgroup_code_text` — `function errgroup_code_text(code:long long):String {`
- `function errgroup_record` — `function errgroup_record(first:Mutex<long long>, cancel:CancelFunc, code:long long):void {`
- `class ErrGroup` — `class ErrGroup {`
- `class ThreadErrGroup` — `class ThreadErrGroup {`

## Methods

- `with_context(parent:Context, runtime:AsyncRuntime):ErrGroup`
- `new(runtime:AsyncRuntime):ErrGroup`
- `context():Context`
- `cancel_all():void`
- `set_limit(limit:long long):void`
- `go(job:ErrJob):void`
- `go_ctx(job:ErrJobCtx):void`
- `try_go(job:ErrJob):bool`
- `wait():long long`
- `task_count():long long`
- `with_context( parent:Context):ThreadErrGroup`
- `new():ThreadErrGroup`
- `context():Context`
- `cancel_all():void`
- `set_limit(limit:long long):void`
- `go(job:ErrJob):void`
- `go_ctx(job:ErrJobCtx):void`
- `try_go(job:ErrJob):bool`
- `wait():long long`
- `task_count():long long`
