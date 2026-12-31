# `std/thread_job.nx`

Import: `import "std/thread_job.nx";` (or the `std:` form where documented in STDLIB.md/NUI.md/WEB.md).

Declarations: 3 top-level, 4 methods.

- `closure once send ThreadJob` — `closure once send ThreadJob():long long;`
- `class ThreadJobHandle` — `class ThreadJobHandle {`
- `function spawn_thread_job` — `function spawn_thread_job(job:ThreadJob ):Result<ThreadJobHandle,int> {`

## Methods

- `id():int`
- `is_alive():bool`
- `join(timeout_ms:long long):int`
- `result():long long`
