# `std/web/task.nx`

Import: `import "std/web/task.nx";` (or the `std:` form where documented in STDLIB.md/NUI.md/WEB.md).

Declarations: 9 top-level, 16 methods.

- `class WebTask` — `class WebTask {`
- `function web_spawn` — `function web_spawn(target:PyThreadTarget, index:long long):Result<WebTask,int> {`
- `class WebChannel` — `class WebChannel<T> {`
- `function web_select2` — `function web_select2(a:WebChannel<long long>, b:WebChannel<long long>, timeout_ms:long long):long long {`
- `function web_task_now_ms` — `function web_task_now_ms():long long {`
- `class WebContextToken` — `class WebContextToken {`
- `function web_context_background` — `function web_context_background():WebContextToken {`
- `function web_context_with_timeout` — `function web_context_with_timeout( timeout_ms:long long):WebContextToken {`
- `function web_context_with_deadline` — `function web_context_with_deadline( deadline_ms:long long):WebContextToken {`

## Methods

- `start():Result<long long,int>`
- `join(timeout_ms:long long):Result<long long,int>`
- `is_alive():bool`
- `send(value:T):Result<long long,int>`
- `send_timeout(value:T, timeout_ms:long long):Result<long long,int>`
- `try_send(value:T):Result<long long,int>`
- `recv():Result<T,int>`
- `recv_timeout(timeout_ms:long long):Result<T,int>`
- `try_recv():Result<T,int>`
- `close():void`
- `is_closed():bool`
- `length():long long`
- `cancel():void`
- `is_cancelled():bool`
- `remaining_ms():long long`
- `wait(timeout_ms:long long):bool`
