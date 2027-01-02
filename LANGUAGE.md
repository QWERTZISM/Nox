# Nox language reference — 0.122.3

Versioned reference for the language as implemented by the 0.122.3
compiler. This document describes the surface language; the normative
rules are in [SEMANTICS.md](SEMANTICS.md) (S0–S9), and where the two
disagree SEMANTICS.md and the test suites win. Every `Nox` code block
in this file is extracted and checked by `tests/release.py` in
`make test`, so examples cannot silently rot.

Nox is a statically typed, ahead-of-time compiled systems language:
C's machine model and layout, checked arithmetic, lexical ownership
with deterministic cleanup, no garbage collector, no mandatory object
runtime. The compiler is written in Nox (`bootstrap/`) with a C17 seed
for bootstrap/recovery and an LLVM backend.

## Programs and entry

There is no required `main`: top-level statements run in order.
Semicolons terminate statements; braces delimit blocks; conditions
take no parentheses.

```Nox
let total: long long = 0;
for i in range(0, 5) {
    total = total + i;
}
print(total);
```

## Print and f-strings (0.76)

`print` is Python-style: any number of typed positional arguments,
printed space-separated with a trailing newline by default, plus
keyword arguments `sep` (string), `end` (string), `file` (the bare
names `stdout` or `stderr` only) and `flush` (bool). Arguments are
evaluated left to right; each must be a scalar, string or bool value
(records and callbacks are rejected at compile time). The historic
single-argument `print(x);` keeps its exact previous meaning and IR.
`defer print(...)` captures the argument values at the defer point
and prints at cleanup, like other deferred calls.

```Nox
let age = 30;
print("your age is", age, "old");
print("a", "b", sep="-", end="!\n");
print("diagnostic", file=stderr);
print("x", end="", flush=true);
print();
```

F-strings interpolate: `f"your age is {age}"`. A plain string never
interpolates — `"plain {age}"` prints literally, so existing brace
literals keep their meaning. Inside an f-string, `{{` and `}}` are
literal braces, a single `}` is a compile error, and each field is
an arbitrary typed expression with an optional conversion (`!r`
basic repr, `!s` string form; `!a` is not supported) and an optional
Python format spec `[[fill]align][sign][#][0][width][.precision][type]`
with align `< > = ^`, types `b c d e E f F g G n o s x X %`.
Grouping (`,`/`_`), nested replacement fields in a spec and the
debug `=` specifier are compile errors, not silent misprints.
Unknown names and spec/type mismatches are compile-time errors.
Bool formats as `true`/`false` (not Python `True`/`False`) and the
default float conversion is `%g`, so `f"{1.0}"` is `1`. An f-string
with fields needs hosted executable mode (it builds text in the
dynamic text arena); a literal-only f-string is a static string.
The C seed mirrors Python-style `print` but rejects f-strings with
a clear error (SEMANTICS S9).

```Nox
let age = 30;
let pi = 3.14159;
print(f"your age is {age}");
print(f"pi={pi:.2f} {age:05d} {age:#x} {{literal}}");
print("plain {age} stays literal");
```

Legacy `string` values also compare with `<`, `>`, `<=`, `>=`
(byte-wise `strcmp` order, 0.76); `==`/`!=` are unchanged. Records
may define ordered comparison operators (`<`, `>`, `<=`, `>=`) the
same way they define `==`/`!=`.

## List and dict literals (0.89)

Python-style literals build the existing collections:
`[1, 2, 3]` is a `Vector<long long>` and `{"a": 1}` is a
`HashMap<string,long long>` (import `std/vector.nx` /
`std/hashmap.nx` first). The element, key and value types are
inferred from the first element, or taken from the expected
type when one is known (annotation, parameter, return type,
field, outer element), so `let xs:Vector<int> = [5, 6];` is a
`Vector<int>`. Integer literals infer `long long`, matching
`let x = 1;`; a float first element makes later integer
literals `double`. Literals nest (`[[1, 2], [3]]`,
`{"row": [1, 2]}`), allow a trailing comma, and evaluate
elements left to right. They are homogeneous: a later element
of another type is a compile error naming both types
(`list element type mismatch in literal: expected long long,
got string; literals are homogeneous, annotate or cast`).
Empty literals have nothing to infer from and require the
expected type: `let xs:Vector<int> = [];`,
`let m:HashMap<string,int> = {};`. Dict keys must be integers
or `string` (the `HashMap` key rule); a duplicate key replaces
the earlier value, as `put` does. Ownership is the
collections' own (S6.7): elements transfer in (`move x` for
move-only elements), the literal is a move-only resource that
needs a binding, return or argument like `Vector<T>()` itself,
and the old constructor + `push`/`put` form is unchanged. A
temporary literal can be used directly — `[1, 2, 3].length()`,
`[10, 20][1]`, `{"a": 42}.get("a").unwrap()` — and is destroyed
exactly once after the use. The canonical let-bound literal
emits the same IR as the old form (constructor, then one
`push`/`put` per element; parity-proven in
`tests/literals.py`), so there is no performance cost.

Indexing works on any `Vector`/`HashMap` value, literal or
old-form, bound or field-held (`bag.items[2]`): `xs[i]` reads
(negative `i` wraps from the end like Python, out of range
panics `index out of bounds`), `xs[i] = v` writes through
`set`, `m[k]` reads the value (a missing key panics
`key not found`; `m.get(k)` remains the `Option` form), and
`m[k] = v` writes through `put`. Indexing copies the element
out, so a move-only element or value is a compile error —
transfer it out with `pop`, `remove` or `take`. Writing
through a `const` binding is rejected. Literals and indexing
are frontend-only; the C seed rejects them (SEMANTICS S9,
S6.13).

```Nox
import "std/vector.nx";
import "std/hashmap.nx";
let xs = [1, 2, 3];
xs[1] = 20;
print(xs[0] + xs[1] + xs[-1]);
let scores = {"red": 10, "blue": 42};
scores["red"] = 12;
print(scores["red"] + scores["blue"]);
let nested = [[1, 2], [3]];
print(nested.length() + [10, 20, 30][2]);
let empty:Vector<int> = [];
print(empty.length());
```

## Types

C-style scalar names: `bool`, `char`, `short`, `int`, `long`,
`long long`, the `unsigned` forms, fixed-width `int8_t`…`uint64_t`,
`size_t`, `float`, `double`, and `string` (a NUL-terminated byte
pointer, not an owned text type — see Non-goals). Declarations put
the name before the type; the type may be inferred from the
initializer. `let` is mutable, `const` is not.

```Nox
const limit: int = 10;
let ratio: double = 1.5;
let name = "Nox";
print(limit);
print(ratio);
print(name);
```

There are **no implicit conversions at all**, not even widening
(SEMANTICS S2). Explicit casts are checked and panic out of range.
Integer `+`, `-`, `*` are checked at the operand width and panic on
overflow; division truncates toward zero; the remainder takes the
dividend's sign. Floating point is IEEE and never panics. A panic
prints its reason and source location and exits 101 (next section).

When wrapping is the intended algorithm — hashing, checksums, and
other modulo-2^width arithmetic — ask for it explicitly with the
reserved intrinsics `wrapping_add`, `wrapping_sub`, `wrapping_mul`,
`wrapping_neg`, `wrapping_div`, `wrapping_rem`, `wrapping_shl`, and
`wrapping_shr` (SEMANTICS S3.7). Both operands must have the same
integer type; the result wraps at that width instead of panicking.
`wrapping_div`/`wrapping_rem` still panic on a zero divisor, and
wrapping shift counts are masked modulo the width. Ordinary
operators never wrap.

```Nox
let a: int = 2147483647;
print(wrapping_add(a, 1));
let b: unsigned char = 250;
let c: unsigned char = 10;
print(wrapping_add(b, c));
print(wrapping_mul(b, c));
```

## Functions

```Nox
function add(a: int, b: int): int {
    return a + b;
}
function twice<T>(value: T): T {
    return value + value;
}
print(add(20, 22));
print(twice<int>(21));
```

Functions may be generic (`<T>`), may overload by arity, and plain
integer self-recursion in accumulator form is compiled to a loop
with checked arithmetic preserved. `defer` registers cleanup that
runs last-in-first-out on every exit path, with argument values
snapshotted at the `defer` statement (S6).

## Control flow

`if`/`else`, `while`, `for i in range(lo, hi)`, `switch` over enums
and integers, `match`, `break`, `continue`, `return`. Evaluation
order is left-to-right, normatively.

```Nox
enum State { cold, warm, done }
let state: State = State.warm;
switch state {
    case State.cold: { print("cold"); }
    case State.warm: { print("warm"); }
    case State.done: { print("done"); }
}
```

Patterns may also be `_`, a binder name (an immutable copy of the
subject, scoped to the arm), an integer range `lo..hi` (matching
`lo <= subject < hi`), or carry a guard (`case x if x > 10: { ... }`,
evaluated only when the pattern matches). Or-patterns are
comma-separated in `switch` and `|`-separated in the `match`
expression: `match(n, 0..10: "small", x: "big")`. The checker is
exact: a missing enum variant is named in the error, guarded arms
never count toward exhaustiveness, and an arm already covered by
earlier unguarded arms is rejected. Payload enum variants do not
exist yet; `Option`/`Result` are the sum types. An `if` guard also
narrows bounds checks in its then-branch when the whole branch
provably cannot invalidate it (`if i >= 0 && i < len(v) { print(v[i]); }`
needs no second check; mutating `i` inside keeps the check).

## Structs, classes, interfaces

Structs are plain C-layout records (`packed` gives alignment 1).
Classes add constructors, methods, properties, access control,
destructors, single inheritance and virtual dispatch; interfaces
declare method sets with optional constraints. Classes are optional:
procedural code needs no object runtime.

```Nox
struct Point { x: int; y: int; }
class Counter {
    public property value: int;
    public constructor(start: int) { self.value = start; }
    public function bump(): void { self.value = self.value + 1; }
    destructor() { }
}
let p: Point = Point(3, 4);
let counter = Counter(41);
counter.bump();
print(p.x + p.y);
print(counter.value);
```

## Closures (0.77)

A closure literal has explicit captures with explicit types; there
are no implicit captures. Modes: `copy` (copyable types only),
`move` (consumes the original binding), `borrow` (shared; observes
later scalar mutation, cannot escape), `borrow_mut` (exclusive;
assignable in the body, the captured binding is inaccessible while
the closure is live — `drop(closure)` ends the borrow), and `rec`
(recursive self-capture through a named closure type). Undeclared
captures, duplicate captures and parameter/local shadowing of a
capture are compile errors.

```Nox
closure Adder(x:int):int;
closure mut Counter():int;
let base:int=40;
let f:Adder=closure [copy base:int] (x:int):int { return x+base; };
let n:int=0;
let inc:Counter=closure mut [copy n:int] ():int { n=n+1; return n; };
print(f(2));
print(invoke(f,1));
print(inc());
print(inc());
```

An inferred literal (`let inc=closure mut ...`) is a unique
environment value inline: no heap allocation, direct call, copyable
only when it is an Fn closure whose captures are copy/borrow of
copyable types; FnMut/FnOnce and move/borrow_mut environments are
move-only. A named closure type (`closure`, `closure mut`,
`closure once`) is an erased fat value `{call, cleanup, env, own}`
with one heap environment allocation and deterministic cleanup of
captures exactly once; it can be passed, returned, assigned,
stored in a struct/class field or a `Vector`, and heterogeneous
literals erase to the same named type. Conversion from a literal
or inferred environment happens where a named type is expected
(declaration, assignment, argument, return, field, collection
push/set); Fn converts to FnMut/FnOnce and FnMut to FnOnce, never
the reverse, and signatures must match exactly. Passing a named
closure or a move-only environment transfers ownership implicitly
(no `move` keyword needed, though it is accepted). FnOnce values
are consumed by their call, which then destroys the environment;
the call requires a named local binding (move a field/element out
first). Borrowed closures cannot escape: conversion to a named
type, return, field/collection store and passing to a named-type
parameter are rejected; local calls and generic parameters that
only call it are fine. Nested closures, closures capturing a
generic `T`, generic `apply<T>(f:T)` over inferred or named
closures, and recursion via `[rec name:Named]` are supported.
Limits: no closure values in globals/statics, no `defer` of a
closure call, no closure types in namespace modules or
separate-units mode, erased closures need a hosted or custom
allocator, and closures are frontend-only (the C seed rejects
them, SEMANTICS S9). `closure` and the `__nx_` prefix are reserved
names.

## Async fibers (0.78; M:N scheduler + preemption 0.115)

`import "std/async.nx";` adds stackful tasks: each task is a
`closure once` job running on its own mmap stack with a guard
page. The default scheduler is one worker thread with FIFO
order (the exact 0.78 cooperative behaviour);
`async_set_workers(n)` (1..64, or `NX_ASYNC_WORKERS`) before
`run()` opts into an M:N pool: per-worker run deques, a global
queue for external spawns/wakes, and work stealing (half the
busiest peer deque, counters via `async_steals()` /
`async_stolen_tasks()` / `async_worker_tasks(i)`). Spawn is
legal from any task or OS thread; tasks may migrate between
workers, so captures must be `Send` and shared state `Sync`
(checked). Preemption is on by default (10 ms quantum,
`async_set_preemption(on, quantum_ms)`, `NX_ASYNC_PREEMPT=0`
disables): a timer thread SIGURGs a worker whose task overran
its quantum while other work is ready or a timer expired, and
the handler switches to the scheduler only when the
interrupted PC is inside compiler-generated code, so seam/libc
critical sections are never preempted mid-operation. A
generated-code range is read from the `.nixgen` ELF section
the bridge groups compiler-generated functions into, so
stripped `-O2` binaries preempt too; a binary linked without
that section (and without a `mini_*` symtab) reports
preemption unavailable (`async_preemption_enabled()` false,
enabling returns -38) and stays cooperative, labelled;
extern/FFI code is not
preempted. There is no new
`spawn`/`go` syntax in 0.78 — `runtime.spawn(closure once
[move x:T] ():void { ... })` is the spawn form, so capture rules
are exactly the closure rules: `copy`/`move` captures may escape
into a task, `borrow`/`borrow_mut` captures are rejected by the
compiler. Captured state lives across yields because the whole
stack is preserved.

```Nox
import "std/async.nx";
let runtime=AsyncRuntime();
let ch=AsyncChannel<long long>(1);
let producer=runtime.spawn(
    closure once [copy ch:AsyncChannel<long long>] ():void {
        let rc=ch.send(40);
        let rc2=ch.send(2);
    });
let consumer=runtime.spawn_result(
    closure once [copy ch:AsyncChannel<long long>] ():long long {
        let a=ch.recv();
        let b=ch.recv();
        return a.unwrap()+b.unwrap();
    });
print(runtime.run());
print(consumer.result());
```

API: `AsyncRuntime.spawn/spawn_named/spawn_result/spawn_result_named/spawn_stack/run/set_workers/workers`,
`async_set_workers/async_workers/async_set_preemption/async_preemption_enabled`,
`async_steals/async_stolen_tasks/async_preemptions/async_ready_tasks/async_global_queue_len/async_worker_tasks`,
`AsyncTask.join/join_timeout/cancel/result/state`,
`async_yield`, `async_sleep_ms`, `async_cancelled`,
`AsyncChannel<T>` (capacity 0 is rendezvous, capacity > 0 is a
bounded ring buffer whose `send` parks when full —
backpressure; `send_timeout`/`try_send`/`recv_timeout`/
`try_recv`/`close` drain-then-closed), `AsyncSelectSet<T>`
(build once with `push`, then `select(ms)`/`try_select()`
per call with no clone; `async_select`/`async_try_select`
over a `Vector<AsyncChannel<T>>` remain, pass
`chans.clone()`; the timeout argument is the timer arm, scan
start rotates for fairness), `AsyncScope` (structured join,
timeout cancels, destruction cancels and joins),
`async_await_readable/writable` (epoll, level-triggered),
`async_pipe` and byte fd helpers, `async_main`. Status codes:
0 ok, 1 cancelled, 2 timeout, 3 channel closed, 4 would block,
5 deadlock (join from outside), negative errno for seam
failures. `runtime.run()` returns 1 on deadlock (parked tasks
nothing can wake).

Limits, labelled: cancellation is cooperative — it is observed
at yield/sleep/channel/select/join/fd-await points.
Preemption bounds starvation (a CPU hog that never yields is
switched out so tickers and timers run, and join timeouts are
enforced against hogs) but does not kill a task that ignores
cancellation; there is no stack-unwinding kill. A panic or
stack-guard fault in a task kills the process (the panic
message names the task id and its `spawn_named` name);
in-process panic isolation is not claimed (use a subprocess or
the `std/web` supervisor). One scheduler per process
(concurrent `run()` returns -16); parallelism is opt-in via
workers (default 1). Holding a `Mutex` across an await blocks
that worker thread (other workers can steal the holder; with
one worker it deadlocks). Plain shared statics are outside
the Send/Sync proof (see RACE.md). Channel
payloads transfer by byte copy and must be trivially
relocatable and zero-drop safe (scalars, `String`, `Vector<T>`,
`Option`/`Result` of those, closure fat values); a class whose
destructor reads its fields is not a valid payload. Send-side
select is not provided. The seam is Linux-only in 0.78
(x86_64 asm context switch, ucontext on other Linux
architectures); Windows/macOS return `-ENOSYS` from
`async_supported()`/spawn rather than faking tasks with
threads. `addr_of(place)` is a new unsafe intrinsic returning
the address of a binding/field/element as an integer (valid
only while the binding is live and unmoved); it is reserved
and frontend-only (SEMANTICS S6.11/S9).

## Send and Sync (0.79)

`Send` and `Sync` are compiler-known marker traits (SEMANTICS
S6.12). A type is `Send` when ownership of a value may move to
another thread or fiber; it is `Sync` when a shared borrow of a
value may be used from several threads at once. Both are
auto-derived: scalars, `bool`, floats, enums and callback types
are `Send + Sync`; a struct/class is `Send`/`Sync` exactly when
every field (including storage element and base class) is;
`Vector<T>`, `Option<T>`, `Result<T,E>`, `HashMap<K,V>` and
owned `String` follow their element types. The legacy `string`
view is neither: it is an untracked raw view, so crossing a
thread boundary with it is a compile error naming the field or
capture — use owned `String`. A type parameter is not known to
be `Send`/`Sync` until bounded: `function f<T:Send>(x:T)`,
`class Box<T:Send & Sync>`, checked at instantiation with the
offending field, capture or type argument named.

Boundaries that require `Send`, checked at the call site: fiber
spawn (`AsyncRuntime`/`AsyncScope` `spawn` family, `async_main`
— the job type is `closure once send`), channel payloads in
both directions (`AsyncChannel`, `WebChannel`, `PyQueue`,
`PyLifoQueue` `send`/`recv`/`put`/`get` family,
`async_select<T:Send>`), and thread spawn (`parallel_run`,
`threading_thread`, `web_spawn`, `PyThread`/`WebTask`
constructors). Shared-borrow `Sync` is required through bounds
and closure capture derivation: a `borrow` capture is never
`Send` and is `Sync` only when the borrowed type is; a
`borrow_mut` capture is neither; FnMut/FnOnce closures are
never `Sync`. Named closure types declare their proof:
`closure [mut|once] [send] [sync] Name(params):ret;` — erasing
a literal into a `send`/`sync` named type checks its captures
at the erasure point, because the erased value no longer knows
them; an unmarked named closure stays local.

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

`import "std/sync.nx";` provides the interior-mutability and
single-thread types: `Mutex<T>` and `RwLock<T>` (cloneable
handles, explicit lock/unlock with owner checks, copy-out
`get` for copyable `T`, `set`/`replace` under the lock;
`Mutex<T>` is `Send + Sync` when `T:Send`, `RwLock<T>` is
`Sync` when `T:Send + Sync`), `AtomicLong`/`AtomicBool`
(seq-cst handle atomics), `Arc<T>` (`Send + Sync` when
`T:Send + Sync`), and the single-thread types `Rc<T>` and
`Local<T>` (`!Send + !Sync`), `Cell<T>`/`RefCell<T>`
(`!Sync`, still `Send`), and `RawPtr<T>` (`!Send + !Sync`; raw
pointer bindings cannot be stored or passed, so the wrapper
makes an address a value the type system refuses to send).
`assert_send<T:Send>(value)` / `assert_sync<T:Sync>(value)`
are identity assertions. Do not hold a `Mutex` across a fiber
await: fibers share one OS thread and the lock is an OS lock.

A type can override derivation only explicitly:
`unsafe impl Send for Foo;`,
`unsafe impl<T:Send> Sync for Mutex<T>;`, or negatively
`impl<T> !Send for Rc<T>;`. A positive impl requires `unsafe`
(the compiler cannot verify it), one impl per type and trait,
and every impl is listed by `--audit-send-sync` and flagged by
lint L011 in user code. Honest boundary vs Rust: there are no
lifetime-parameterized borrows crossing threads, no guard
types (locking is explicit with runtime owner checks), raw
statics and integer addresses from `addr_of`/`string_addr`
remain the programmer's responsibility (`--strict-threads`
covers statics), and a trap still kills the process. This is a
thread-safety type proof for the boundaries above, not a claim
of Rust-class safety overall.

## Panic UX (0.80)

Checked operations (overflow, division by zero, shift, cast,
index/slice bounds, allocation failure), `assert`, `panic`, and
`unreachable` share one failure path (SEMANTICS S0):

```Nox
function boom(x:int):int {
    return x+1;
}
print(boom(2147483647));
```

```text
panic: arithmetic overflow
  at main.nx:2:5 in boom
stack backtrace:
  0: main (+0x15)
  1: <unknown> [0x...]
```

The process exits with code **101**. There is no unwinding:
destructors, `defer` bodies, and libc `atexit` handlers do not
run; stdio is flushed first. Locations are statement-granular.
`NIX_BACKTRACE=0` hides the backtrace, `=full` shows up to 64
frames with addresses including the panic runtime, and any other
value (including unset) shows up to 16 caller frames. Frames are
symbolized from an embedded symbol table, so internal/stripped
functions still name; inlined or tail-called frames may be
missing, foreign frames print `<unknown>`, and there are no
per-frame source lines (use `-g` with addr2line). Windows and
libcs without `backtrace()` print
`stack backtrace: unavailable on this target`.

```Nox
function check(n:int):int {
    assert(n > 0);
    assert(n > 0, "n must be positive");
    assert(n > 0, f"n is {n}");
    if n == 1 { panic(); }
    if n == 2 { panic("something broke"); }
    if n == 3 { panic(f"value {n} broke"); }
    if n == 4 { unreachable(); }
    if n == 5 { unreachable("cannot happen"); }
    return n;
}
print(check(6));
```

`panic`/`unreachable` are terminal statements like `return`;
the assert message is evaluated only when the assertion fails.
Messages are `string` or f-string values. The three names are
reserved, `defer` of them is rejected, and they are not allowed
in interrupt handlers. Inside a fiber task the message gains a
`task: <id> (<name>)` line (name from `spawn_named`/`set_name`)
and the whole process still dies; the `std/web` supervisor
restarts a panicked worker and logs exit 101 with the panic
reason on the inherited worker stderr above its restart line.

A program may define the panic hook (exact signature, top
level, emitted unmangled so another unit can provide it):

```Nox
function nix_panic_handler(reason:string,file:string,
        line:long long,col:long long,func:string,
        msg:string):void {
    print(f"hook saw {reason} at {file}:{line} in {func}");
}
```

Hosted, the hook runs after the message and task line, before
the backtrace and exit 101 (`msg` is null without a message).
Freestanding, the hook is the only reporting path: the runtime
calls it and traps (halts) if it returns; the emitted weak
default does nothing, so with no hook the result is a bare
trap/halt with no console
assumption — the demo kernel prints to the UART and halts in
`wfi`. A panic inside the hook traps immediately. The C seed
mirrors the format, exit code, toggle, hook, and statements
(f-string messages are frontend-only).

## Ownership and memory

Heap buffers are owned values: `alloc(n)` creates an owned array,
`borrow`/`borrow_mut` open lexical view blocks, `slice` views a
range, `move` transfers ownership, `drop` ends it early. The checker
rejects use-after-move, double-drop, borrowing while a raw address
has escaped, and the loop-exposure pattern (an address taken in a
loop body reaching the next iteration). Cleanup — destructors and
defers — runs exactly once on every path, in reverse order.

```Nox
let values: int[] = alloc(3);
borrow_mut values as edit {
    edit[0] = 10;
    edit[1] = 20;
    edit[2] = 12;
}
borrow values as view {
    print(view[0] + view[1] + view[2]);
}
```

Group borrowing (0.117, Valen-inspired churn model): inside an
exclusive borrow, a further `borrow`/`borrow_mut` of the owner joins
the same alias group, so several mutable aliases coexist with no new
syntax and no runtime cost. Mutation through an alias invalidates
nothing; churn does — drop/move/resize of the owner and a live slice
(child-group view) at a reborrow stay rejected, and joining
`borrow_mut` from a shared borrow (upgrade) stays rejected.
`--diag-json` emits one JSON object per diagnostic line
(file/line/col/severity/message) for agents and editors; text
diagnostics remain the default.

Collections in `std/` (`Vector<T>`, `HashMap<K,V>`, `Option<T>`,
`Result<T,E>`) accept move-only element types: transfer in with
`push(move x)`, transfer out with `pop`/`swap_remove`/`remove`/
`take`; copy-out accessors reject move-only elements (S6.7).

Must-use `Result` (0.122, S6.24): a fallible call returning
`Result<T,E>` cannot be silently discarded as a bare statement
— `fallible();` is a compile error. Bind and check it, return
it to propagate the error, or discard it explicitly:

```Nox
import "std/outcome.nx";
function fallible():Result<long long,int> {
    return Result<long long,int>.err(7);
}
let r=fallible();
if r.is_err() { print(r.unwrap_err()); }
let _=fallible();
```

The rule covers method, static, generic and closure calls and
literal statements such as `[fallible()];`; a checked chain
like `[fallible()].pop().is_err();` stays legal. A named
binding or parameter that is never used is also an error
(`let ignored=fallible();`); rename it with a leading `_`
(`let _ignored=fallible();`, `function sink(_r:Result<...>)`)
to discard explicitly. Overwriting a binding before checking
it (`let r=fallible(); r=fallible();`) is also an error;
check first, then reassign freely — the new value must be
checked in turn. Top-level statements need no `main()`.

Bounds checks (0.122, S6.3): indexing traps out of range
(exit 101), but a `for i in range(0,v.length())` loop (or
`range(0,len(a))`, `range(0,storage_count())`, constant
`range(0,N)` over a fixed array) proves `v.at(i)`/`a[i]`/
`s[i]` in range when the body cannot shrink the container,
so the redundant guard — and the `at`/`set` call — is
omitted. Shrinking the container in the body, `while` loops
and computed indices keep the checked form.

Borrowed subranges (0.122, S6.23): `v.view(lo,hi)` /
`s.view(lo,hi)` return a copyable `BorrowedView` index range;
access goes back through the owner (`v.at(view,i)`,
`s.view_equals_text(view,text)`, `s.view_hash(view)`), which
re-validates the range on every access, so stale or forged
views trap instead of dangling, and no clone/substring copy or
owner consumption is needed to read a subrange. For throwaway
text in a loop, `TempArena` (`import "std/arena.nx";`) is a
scoped recyclable arena: `checkpoint()` / append /
`view_since(mark)` / `rewind(mark)` reuses one buffer's
capacity (RSS plateaus) and invalidates pre-rewind views by
epoch; `materialize(view)` is the explicit owned copy. The
legacy `string` arena itself still only releases at exit.

Owned text is `String` (`import "std/string.nx";`, S6.9): a
move-only, length-carrying byte string beside the legacy
NUL-terminated `string` view. `String.from(text)`, `append`,
`append_byte`, `append_repeat`, `length()` O(1), `byte_at(i)`
bounds-checked, `clone()`, `substring`, `equals_text`, `hash()`,
`split_byte`, and `to_string()` (arena copy, traps on embedded
NUL). Bytes, not codepoints; embedded NUL is ordinary content.
Use `String` for building/scanning text; use `string` at C
boundaries.
`unsafe` blocks gate raw pointers, `extern` calls and MMIO; pointer
provenance rules are S5.

## Modules and packages

`import "path.nx";` pulls a sibling module; `import "std:hashmap";`
pulls a standard module inside a package; `import "pkg:name" as n;`
pulls a declared dependency. The Python-inspired library lives
in `std/nx/` (`import "std:nx/json";`, renamed from `std/py/`
in 0.90; `std:py/` was a deprecated alias through 0.95, removed in 0.96,
warning on stderr, identical IR, removed after 0.90).
Library packages declare a
`namespace`. In a plain (non-namespace) module, top-level
declarations may be marked `private` (item 29, S6.25):
`private function`, `private class`/`struct`/`enum`/etc.,
and `private static|global|thread_local|const` storage
resolve only inside their own file; importing modules
cannot reference them. `public` in a plain module is
rejected; namespace units keep public/private exports. Packages are described by `nix.toml`
(name/version/kind, optional `description`, `compiler` constraint
and `targets` list, path dependencies with version constraints)
and pinned by a format-2 `nix.lock` recording origin, constraints,
resolved version and content SHA-256. Since 0.82 a local package
registry (pure-Nox server on std/web, Ed25519-signed envelopes,
deterministic semver resolver with prerelease rule, yank policy,
content-addressed cache and offline mirrors) installs into
`vendor/<name>/` and pins envelope hash/signature/public key in
the lock; path/vendored dependencies keep working offline. No
public registry/domain exists yet. See PACKAGES.md.

## C interoperability

`extern function` declares a C function (calls require `unsafe`);
`callback` declares a function-pointer type. Library mode
(`obj --lib`) exports Nox functions to C as `mini_<name>`. Only
FFI-safe shapes cross: scalars, string parameters, callbacks, and
structs by value with per-target aggregate coercion (0.81:
SysV/AAPCS64/Win64/RISC-V/AAPCS32, nested/packed/>16B included;
classes/closures/resource records rejected). See S7.1a/S7.1b and
`projects/nixstats/` for a shipped example.

Remaining-C depth (0.101, CINTEROP.md): arbitrary inline
assembly with constraints/clobbers (`asm_i64`/`asm_i32`/
`asm_f64`/`asm_f32`/`asm_void`/`asm_v4i32`/`asm_v4f32` plus
x86-gated `_x86` forms, up to 8 constraint-typed inputs
including FP/SIMD/memory operands, unsafe-only,
control-flow templates rejected),
checked raw-pointer byte arithmetic and pointer/integer
casts (`ptr_byte_offset`, `ptr_to_int`, `int_to_ptr` with
null/alignment traps), backward-only cleanup-checked
`label`/`goto`, `_Generic`-like `select_type`, 8/16-bit
and fetch-and/or/xor atomics, and `std/cinterop.nx` for
C varargs both directions, checkpoint (setjmp equivalent
with invalid-jump errors instead of UB, plus a checker
gate: jumping while cleanup is live needs an explicit
`unsafe` acknowledgement or dropping the resources
first), and POSIX signal
capture/blocking. `nx cheader` translates C headers to
bindings. C bitfield declarations, forward goto, variadic
extern declarations and in-source preprocessor remain
deliberate exclusions (CINTEROP.md).

## Targets

`x86_64`, `aarch64`, `armv7`, `riscv64` (Linux; the latter three
executed under qemu with freestanding boot markers), plus
`windows` (x86_64-pc-windows-gnu, COFF/PE, executed under Wine),
`macos` and `macos-arm64` (Mach-O, linked against an authored
libSystem stub, not executed). Native Windows/macOS smoke tests are
still owed; the evidence matrix is in README.md and SEMANTICS S8.
Freestanding builds (`--freestanding`) target bare metal with a
custom allocator contract (`std/allocator.h`).

## Tooling

- `nxc-self check|build|ir|obj|asm|cfg` — the compiler driver
  (`-O0`/`-O2`, `-g` DWARF line info, `--audit-heap`, `--race` (ThreadSanitizer
instrumentation, RACE.md),
  `--strict-threads`, `--target`, `--lib`, `--freestanding`,
  `--cpu generic|x86-64-v2|x86-64-v3|x86-64-v4` (0.86; default
  generic, opt-in levels require that CPU at runtime)).
- `nx init|lock|check|build|run|test` — package lifecycle.
- `nx publish|install|search|info|yank|register|keygen` —
  registry client (0.82, PACKAGES.md); `nx registry-serve` runs
  the pure-Nox registry server.
- `nx fmt` — canonical formatter (token/comment/string preserving,
  idempotent, IR-preserving over the corpus).
- `nx lint` — L001 unused binding, L003 unreachable, L005
  reserved-name near-miss, L006 discarded `len()`, L007 TODO/FIXME.
- `nx doc` — API Markdown from declarations and doc comments.
- `nx lsp` — stdio language server: incremental sync, diagnostics
  from the real checker with exact ranges, completion, hover,
  definition, references, rename, document/workspace symbols,
  semantic tokens, signature help, formatting and range
  formatting. Analysis is textual over the open document.
- `-g` — DWARF function/line plus variable locations (parameters,
  locals, struct/class/closure-env composite types with member
  offsets); gdb `print`/`step` proof in tests/tooling.py.

## Limits and guard budgets

Combined source cap 4 MiB, 256 modules per load, 512 specialization
budget, 16 MiB bridge buffer, and resource guard budgets (2,097,152
indexing tokens; 16,777,216 scanned tokens; 8,192 bindings per body;
32,768 enums/interfaces; 65,536 callbacks; raised in 0.107) that
reject with located diagnostics rather than
exhausting memory. These can reject legitimate large sources; they
are documented limits, not silent failures.

## Non-goals and missing pieces (0.62)

Python-named standard library tier 1 landed in 0.62
(`std/nx/*.nx`, STDLIB.md): os, sys, pathlib, io, math, random,
time, datetime, json, re, string, collections, itertools,
functools, hashlib, base64, urllib_parse, csv, struct, array,
heapq, bisect, statistics — Python names/behavior in Nox typed
semantics, hosted-only and frontend-only. Not present, and not
claimed: sockets, HTTP, TLS (tier 2),
async, and garbage collection. The former text cliff is fixed for
code using `String`: the 0.54 text kernel (187x C, 359 MiB RSS)
measures 0.84x C at 11.5 MiB RSS rewritten with `String` (0.61,
spawn-floor bound; legacy `string` concat/index loops keep the old
cost). Trusted-length primitives
`text_byte`/`text_part`/`text_join` exist for compiler-internal use;
the names are reserved and over-stating a length is a contract
violation that can read adjacent memory. Input is trusted: the
compiler is not hardened against hostile source beyond the guard
budgets and adversarial no-crash testing (0.49).
