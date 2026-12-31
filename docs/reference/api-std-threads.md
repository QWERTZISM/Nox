# `std/threads.nx`

Import: `import "std/threads.nx";` (or the `std:` form where documented in STDLIB.md/NUI.md/WEB.md).

Declarations: 5 top-level, 0 methods.

- `function parallel_run` — `function parallel_run(count:int,work:Worker):int {`
- `function mutex_lock` — `function mutex_lock(slot:int):void {unsafe {nix_lock(slot);}}`
- `function mutex_unlock` — `function mutex_unlock(slot:int):void {unsafe {nix_unlock(slot);}}`
- `function mutex_try_lock` — `function mutex_try_lock(slot:int):bool {unsafe {return nix_try_lock(slot)!=0;}}`
- `function thread_yield` — `function thread_yield():void {unsafe {nix_yield();}}`
