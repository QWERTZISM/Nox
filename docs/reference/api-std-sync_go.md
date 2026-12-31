# `std/sync_go.nx`

Import: `import "std/sync_go.nx";` (or the `std:` form where documented in STDLIB.md/NUI.md/WEB.md).

Declarations: 8 top-level, 32 methods.

- `closure once send OnceJob` — `closure once send OnceJob():void;`
- `function synci_lock_acquire` — `function synci_lock_acquire(lock_id:int):void {`
- `function synci_lock_release` — `function synci_lock_release(lock_id:int):void {`
- `class WaitGroup` — `class WaitGroup {`
- `class Once` — `class Once {`
- `class Pool` — `class Pool<T> {`
- `class SyncMapState` — `class SyncMapState<K,V> {`
- `class SyncMap` — `class SyncMap<K,V> {`

## Methods

- `new():WaitGroup`
- `clone():WaitGroup`
- `add(delta:long long):void`
- `done():void`
- `count():long long`
- `wait(timeout_ms:long long):bool`
- `new():Once`
- `clone():Once`
- `done():bool`
- `do(job:OnceJob):bool`
- `new(max_size:long long):Pool<T>`
- `clone():Pool<T>`
- `get():Option<T>`
- `put(value:T):bool`
- `length():long long`
- `hits():long long`
- `misses():long long`
- `drops():long long`
- `drain():long long`
- `new():SyncMap<K,V>`
- `clone():SyncMap<K,V>`
- `load(key:K):Option<V>`
- `store(key:K,value:V):void`
- `load_or_store(key:K,value:V ):Option<V>`
- `load_and_delete(key:K):Option<V>`
- `delete(key:K):bool`
- `swap(key:K,value:V):Option<V>`
- `compare_and_swap(key:K,old:V, new_value:V):bool`
- `compare_and_delete(key:K, old:V):bool`
- `length():long long`
- `keys():Vector<K>`
- `clear():void`
