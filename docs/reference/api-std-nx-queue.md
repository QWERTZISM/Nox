# `std/nx/queue.nx`

Import: `import "std/nx/queue.nx";` (or the `std:` form where documented in STDLIB.md/NUI.md/WEB.md).

Declarations: 3 top-level, 19 methods.

- `class PyQueue` — `class PyQueue<T> {`
- `class PyLifoQueue` — `class PyLifoQueue<T> {`
- `class PyPriorityQueue` — `class PyPriorityQueue {`

## Methods

- `qsize():long long`
- `empty():bool`
- `full():bool`
- `put_nowait(value:T):Result<long long,int>`
- `put(value:T,timeout_ms:long long):Result<long long,int>`
- `get_nowait():Result<T,int>`
- `get(timeout_ms:long long):Result<T,int>`
- `task_done():Result<long long,int>`
- `join(timeout_ms:long long):bool`
- `qsize():long long`
- `empty():bool`
- `put_nowait(value:T):Result<long long,int>`
- `get_nowait():Result<T,int>`
- `get(timeout_ms:long long):Result<T,int>`
- `qsize():long long`
- `empty():bool`
- `put(priority:long long,value:long long):void`
- `get_nowait():Result<long long,int>`
- `get(timeout_ms:long long):Result<long long,int>`
