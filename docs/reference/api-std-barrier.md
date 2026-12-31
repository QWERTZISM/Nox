# `std/barrier.nx`

Import: `import "std/barrier.nx";` (or the `std:` form where documented in STDLIB.md/NUI.md/WEB.md).

Declarations: 15 top-level, 42 methods.

- `function sync_err_timeout` — `function sync_err_timeout():long long {return 1;}`
- `function sync_err_broken` — `function sync_err_broken():long long {return 2;}`
- `function sync_err_invalid` — `function sync_err_invalid():long long {return 3;}`
- `function sync_err_overflow` — `function sync_err_overflow():long long {return 4;}`
- `function barri_lock` — `function barri_lock(lock_id:int):void {`
- `function barri_unlock` — `function barri_unlock(lock_id:int):void {`
- `function barri_cond_wait` — `function barri_cond_wait(cond_id:int,lock_id:int, timeout_ms:long long):void {`
- `function barri_notify_all` — `function barri_notify_all(cond_id:int):void {`
- `function barri_now_ms` — `function barri_now_ms():long long {`
- `function barri_deadline` — `function barri_deadline(timeout_ms:long long):long long {`
- `function barri_remaining` — `function barri_remaining(deadline:long long):long long {`
- `struct BarrierWait` — `struct BarrierWait {`
- `class Barrier` — `class Barrier {`
- `class CountDownLatch` — `class CountDownLatch {`
- `class Semaphore` — `class Semaphore {`

## Methods

- `try_new(parties:long long) :Result<Barrier,long long>`
- `new(parties:long long):Barrier`
- `clone():Barrier`
- `strong_count():long long`
- `parties():long long`
- `phase():long long`
- `n_waiting():long long`
- `is_broken():bool`
- `breaks():long long`
- `wait() :Result<BarrierWait,long long>`
- `wait_timeout(timeout_ms:long long) :Result<BarrierWait,long long>`
- `abort():void`
- `reset():void`
- `try_new(count:long long) :Result<CountDownLatch,long long>`
- `new(count:long long) :CountDownLatch`
- `clone():CountDownLatch`
- `strong_count():long long`
- `count():long long`
- `initial_count():long long`
- `is_open():bool`
- `count_down():bool`
- `count_down_n(n:long long) :long long`
- `try_wait():bool`
- `wait_timeout(timeout_ms:long long) :bool`
- `wait():void`
- `try_with_max(permits:long long, maximum:long long):Result<Semaphore,long long>`
- `try_new(permits:long long) :Result<Semaphore,long long>`
- `new(permits:long long) :Semaphore`
- `with_max(permits:long long, maximum:long long):Semaphore`
- `clone():Semaphore`
- `strong_count():long long`
- `permits():long long`
- `max_permits():long long`
- `waiters():long long`
- `total_acquired():long long`
- `total_released():long long`
- `acquire_n(n:long long, timeout_ms:long long):bool`
- `acquire_timeout(timeout_ms:long long) :bool`
- `try_acquire():bool`
- `acquire():void`
- `release_n(n:long long) :Result<long long,long long>`
- `release() :Result<long long,long long>`
