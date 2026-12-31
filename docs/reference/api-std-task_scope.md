# `std/task_scope.nx`

Import: `import "std/task_scope.nx";` (or the `std:` form where documented in STDLIB.md/NUI.md/WEB.md).

Declarations: 15 top-level, 33 methods.

- `function task_scope_empty_code` — `function task_scope_empty_code():long long {return -1001;}`
- `function task_scope_closed_code` — `function task_scope_closed_code():long long {return -1002;}`
- `function task_scope_bad_limit_code` — `function task_scope_bad_limit_code():long long {return -1003;}`
- `function task_scope_lost_code` — `function task_scope_lost_code():long long {return -1004;}`
- `class CancelToken` — `class CancelToken {`
- `closure once send ScopeJobLL` — `closure once send ScopeJobLL(tok:CancelToken) :Result<long long,long long>;`
- `class Task` — `class Task<T> {`
- `class TaskScope` — `class TaskScope {`
- `function fork_timeout` — `public function fork_timeout<T:Send,F:Send>( timeout_ms:long long,job:F) :Result<T,long long> {`
- `function par_map` — `public function par_map<T:Send,F:Send>( jobs:Vector<F>,limit:long long) :Result<Vector<T>,long long> {`
- `function task_scope_poll` — `function task_scope_poll():void {`
- `function task_scope_join_discard` — `function task_scope_join_discard<T>( tasks:Vector<Task<T>>):void {`
- `function task_all` — `function task_all<T>(tasks:Vector<Task<T>>) :Result<Vector<T>,long long> {`
- `function task_race` — `function task_race<T>(tasks:Vector<Task<T>>) :Result<T,long long> {`
- `function task_race_ok` — `function task_race_ok<T>(tasks:Vector<Task<T>>) :Result<T,Vector<long long>> {`

## Methods

- `new_root():CancelToken`
- `child_of(parent:Context) :CancelToken`
- `clone():CancelToken`
- `context():Context`
- `is_cancelled():bool`
- `err():long long`
- `check():long long`
- `cause():String`
- `remaining_ms():long long`
- `cancel():bool`
- `cancel_cause(cause:string):bool`
- `sleep_ms(ms:long long):int`
- `id():long long`
- `token():CancelToken`
- `is_joined():bool`
- `is_done():bool`
- `cancel():bool`
- `peek_state():long long`
- `peek_code():long long`
- `join():Result<T,long long>`
- `join_timeout(timeout_ms:long long) :Result<T,long long>`
- `new(runtime:AsyncRuntime) :TaskScope`
- `with_context(parent:Context, runtime:AsyncRuntime):TaskScope`
- `with_timeout(parent:Context, runtime:AsyncRuntime,timeout_ms:long long) :TaskScope`
- `token():CancelToken`
- `context():Context`
- `task_count():long long`
- `is_closed():bool`
- `cancel():void`
- `fork<T:Send,F:Send>(job:F):Task<T>`
- `fork_named<T:Send,F:Send>( name:string,job:F):Task<T>`
- `wait():void`
- `cancel_and_wait():void`
