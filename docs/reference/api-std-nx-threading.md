# `std/nx/threading.nx`

Import: `import "std/nx/threading.nx";` (or the `std:` form where documented in STDLIB.md/NUI.md/WEB.md).

Declarations: 16 top-level, 29 methods.

- `class PyThread` — `class PyThread {`
- `function threading_thread` — `function threading_thread(target:PyThreadTarget,index:long long, name:string):PyThread {`
- `function threading_current_ident` — `function threading_current_ident():long long {`
- `function threading_active_count` — `function threading_active_count():long long {`
- `function pyi2_lock_new` — `function pyi2_lock_new(recursive:bool):int {`
- `function pyi2_event_new` — `function pyi2_event_new():int {`
- `function pyi2_sem_new` — `function pyi2_sem_new(value:long long):int {`
- `function pyi2_cond_new` — `function pyi2_cond_new():int {`
- `class PyLock` — `class PyLock {`
- `function threading_lock` — `function threading_lock():PyLock {return PyLock(false);}`
- `function threading_rlock` — `function threading_rlock():PyLock {return PyLock(true);}`
- `class PyEvent` — `class PyEvent {`
- `class PySemaphore` — `class PySemaphore {`
- `function threading_semaphore` — `function threading_semaphore(value:long long):PySemaphore {`
- `function threading_bounded_semaphore` — `function threading_bounded_semaphore(value:long long):PySemaphore {`
- `class PyCondition` — `class PyCondition {`

## Methods

- `set_daemon(daemon:bool):void`
- `is_daemon():bool`
- `get_name():String`
- `start():Result<long long,int>`
- `is_alive():bool`
- `join(timeout_ms:long long):Result<long long,int>`
- `ident():long long`
- `is_recursive():bool`
- `raw_id():int`
- `acquire():Result<long long,int>`
- `acquire_timeout(timeout_ms:long long):Result<long long,int>`
- `acquire_nowait():bool`
- `release():Result<long long,int>`
- `locked():bool`
- `close():void`
- `set():void`
- `clear():void`
- `is_set():bool`
- `wait(timeout_ms:long long):bool`
- `close():void`
- `acquire(timeout_ms:long long):bool`
- `release():Result<long long,int>`
- `close():void`
- `acquire():Result<long long,int>`
- `release():Result<long long,int>`
- `wait(timeout_ms:long long):bool`
- `notify(count:long long):void`
- `notify_all():void`
- `close():void`
