# Send and Sync

## The problem

Two threads touching the same memory without synchronization
is a data race: torn reads, lost updates, use-after-free. The
classic defences are discipline ("only touch this from the UI
thread", written in a comment) and locks sprinkled by hand.
Both fail silently when someone new crosses the boundary.

## Why this feature exists

Since 0.79 the compiler proves which types may cross a thread
boundary. `Send` means ownership of a value may move to
another thread or fiber. `Sync` means a shared borrow may be
used from several threads at once. Both are derived
automatically from your fields: a struct of scalars is
`Send + Sync`; add a field that is not, and the struct stops
being `Send`/`Sync`, with the diagnostic naming that field.
Fiber spawn, channel payloads and thread spawn require
`Send`; `T: Send` / `T: Sync` bounds let generic code state
the requirement once.

## What breaks without it

Without the proof, sending a single-thread reference-counted
value (`Rc`) into a task, or a legacy `string` view whose
storage may die, compiles fine and races at runtime. With it,
those programs are compile errors at the boundary, and the
fix is mechanical: `Arc` instead of `Rc`, owned `String`
instead of `string`, `Mutex`/`AtomicLong` for shared state.

## Syntax

Bounds look like other constraints: `function f<T:Send>(x:T)`.
Named closure types declare their proof:
`closure once send Job():void;` — captures are checked when a
literal is erased into the named type. `std/sync.nx` provides
`Mutex<T>`, `RwLock<T>`, `AtomicLong`, `AtomicBool`, `Arc<T>`
(the `Sync` interior-mutability types) and `Rc<T>`, `Local<T>`,
`Cell<T>`, `RefCell<T>`, `RawPtr<T>` (single-thread types).

```Nox
import "std/sync.nx";
import "std/async.nx";
let runtime=AsyncRuntime();
let counter=atomic_long_new(0);
let a=runtime.spawn(closure once [copy counter:AtomicLong] ():void {
    let old=counter.fetch_add(20);
});
let b=runtime.spawn(closure once [copy counter:AtomicLong] ():void {
    let old=counter.fetch_add(22);
});
print(runtime.run());
print(counter.load());
counter.close();
let mutex=Mutex<long long>.new(10);
let shared=assert_sync<Mutex<long long>>(mutex.clone());
print(shared.lock());
shared.set(32);
print(shared.get());
print(shared.unlock());
```
```output
0
42
0
32
0
```

Sharing a `Mutex` clone with another task is fine because
`Mutex<T>` is `Sync` when `T` is `Send`: the lock, not
discipline, protects the value. Do not hold a mutex across a
fiber await — fibers share one OS thread and the lock is an
OS lock, so the waiter can never run.

## Exercise

Write a struct `Session { name:string; }` and try to send it
through an `AsyncChannel<Session>`. Read the diagnostic, then
fix it by changing the field to owned `String`
(`import "std/string.nx";`, construct with
`String.from("...")`).

Solution: the first version is rejected with
``field `name` of `Session`: `string` is not Send`` because a
legacy `string` is an untracked raw view. The `String`
version derives `Send` from its byte vector and crosses.

## Common mistake

Capturing an `Rc` (or a `string`) into a spawned job: the
compiler rejects it naming the capture, because `Rc`'s
reference count is not atomic and a `string` view may dangle.
Use `Arc` for shared ownership, `Mutex`/`AtomicLong` for
shared mutation, and `String` for text that crosses. A second
mistake is writing `unsafe impl Send for MyType;` to silence
the error: that is a proof obligation the compiler cannot
verify, it is listed by `--audit-send-sync` and flagged by
lint L011, and if it lies the race is yours.
