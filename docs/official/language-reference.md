# Nox language reference (0.122.0)

This page is the official summary of the language as implemented
by the 0.122.0 compiler. It is a summary, not the normative
text: [SEMANTICS.md](../../SEMANTICS.md) (S0–S9) is normative,
[LANGUAGE.md](../../LANGUAGE.md) is the full surface reference,
and where they disagree SEMANTICS.md and the test suites win.
Every `Nox` example below was compile-checked and run against
`./nxc-self` before publication, and `tests/docs_examples.py`
re-compiles and re-runs them; the one labelled fragment is marked
as a fragment.

## Grammar summary

Programs are top-level statements, executed in order; no `main`
function is required or expected. Semicolons terminate statements,
braces delimit blocks, and conditions take no parentheses.
Declarations put the name before the type (`let x:int = 1;`), and
the type may be inferred from the initializer. Functions are
declared with the `function` keyword, generics use `<T>`, and the
surface includes `struct`/`class`/`interface`/`enum`/`union`,
`switch`/`match`, `for i in range(lo, hi)`, `while`, `defer`,
`borrow`/`borrow_mut` blocks, `move`, scoped `unsafe`,
`extern function`, and `import`. The compact grammar is in
[reference/grammar.md](../reference/grammar.md); curated chapters
are [types and ownership](../reference/types-ownership.md),
[generics and classes](../reference/generics-classes.md),
[checked arithmetic](../reference/arithmetic-traps.md),
[panic](../reference/panic.md), and
[FFI and ABI](../reference/ffi-abi.md).

```Nox
function add(a:int,b:int):int { return a+b; }
print(add(20,22));
```
```output
42
```

## Types

Scalar names are C-style: `bool`, `char`, `short`, `int`, `long`,
`long long`, the `unsigned` forms, fixed-width
`int8_t`…`uint64_t`, `size_t`, `float`, `double`, and `string`
(a NUL-terminated byte view, not an owned text type; owned text
is `String` from `std/string.nx`). There are **no implicit
conversions at all**, not even widening (SEMANTICS S2); explicit
casts are checked and panic out of range. `let` is mutable,
`const` is not. Collections include arrays, `Vector<T>`,
`HashMap<K,V>`, `Option<T>`, and `Result<T,E>`.

```Nox
const limit:int=10;
let ratio:double=1.5;
let name="Nox";
print(limit);
print(ratio);
print(name);
```
```output
10
1.5
Nox
```

## Ownership

Heap buffers and collections are owned, move-only values: one
owner per resource, `move` transfers ownership, lexical
`borrow`/`borrow_mut` blocks open views, `drop` ends ownership
early, and cleanup (destructors and `defer` bodies, LIFO) runs
exactly once on every non-panic path. The checker rejects
use-after-move, double-drop, and borrowing after a raw address
has escaped. There is no garbage collector.

```Nox
let values:int[]=alloc(3);
borrow_mut values as edit { edit[0]=10; edit[1]=20; edit[2]=12; }
borrow values as view { print(view[0]+view[1]+view[2]); }
```
```output
42
```

## Checked arithmetic

Integer `+`, `-`, `*` are checked at the operand width and panic
on overflow; division truncates toward zero, the remainder takes
the dividend's sign, division by zero panics, and bounds and
casts are checked. Floating point is IEEE and never panics. A
panic prints its reason and source location to stderr and exits
101, with no unwinding (SEMANTICS S0). When wrapping is the
intended algorithm, ask for it explicitly with
`wrapping_add/sub/mul/neg/div/rem/shl/shr`; ordinary operators
never wrap.

```Nox
let a:int=2147483647;
print(wrapping_add(a,1));
print(7/2);
print(-7%2);
```
```output
-2147483648
3
-1
```

## Must-use Result

A fallible call returning `Result<T,E>` cannot be silently
discarded as a bare statement: `fallible();` is a compile error
(SEMANTICS S6.24). Bind and check it, return it to propagate the
error, or discard it explicitly with `let _=...;`. A named
binding that is never checked is also an error; a leading `_`
in the name is the explicit discard.

```Nox
import "std/outcome.nx";
function fallible():Result<long long,int> { return Result<long long,int>.err(7); }
let r=fallible();
if r.is_err() { print(r.unwrap_err()); }
let _=fallible();
```
```output
7
```

## Generics

Functions and classes may be generic (`<T>`), with bounds such
as `<T:Send>` or an interface bound, checked at instantiation.
Plain functions may also overload by arity.

```Nox
function twice<T>(value:T):T { return value+value; }
print(twice<int>(21));
```
```output
42
```

## Classes

Classes add constructors, methods, properties, access control
(`public`/`private`/`protected`), destructors, single
inheritance, and virtual dispatch. Structs are plain C-layout
records (`packed` gives alignment 1). Classes are optional:
procedural code needs no object runtime.

```Nox
class Counter {
 public property value:int;
 public constructor(start:int) { self.value=start; }
 public function bump():void { self.value=self.value+1; }
 destructor() { }
}
let counter=Counter(41);
counter.bump();
print(counter.value);
```
```output
42
```

## Interfaces

Interfaces declare method sets; a class declares conformance
with `implements`, and generic code can bound a type parameter
by an interface. There are no trait objects or associated types
claimed here; dispatch through an interface bound is static.

```Nox
interface Countable { function increment():void; const function get():int; }
class Counter implements Countable {
 private let value:int;
 public constructor(start:int) { self.value=start; }
 public function increment():void { self.value=self.value+1; }
 public const function get():int { return self.value; }
}
let counter=Counter(41);
counter.increment();
print(counter.get());
```
```output
42
```

## Patterns

`switch` and the `match` expression cover enums and integers.
Patterns may be `_`, a binder name, an integer range `lo..hi`
(matching `lo <= subject < hi`), an or-pattern, or carry a guard
(`case x if x > 10:`). The checker is exact: a missing enum
variant is named in the error, guarded arms never count toward
exhaustiveness, and an already-covered arm is rejected.
**Payload enum variants are not implemented**; `Option` and
`Result` are the sum types.

```Nox
enum State { cold, warm, done }
let state:State=State.warm;
switch state {
 case State.cold: { print("cold"); }
 case State.warm: { print("warm"); }
 case State.done: { print("done"); }
}
let n:int=42;
print(match(n, 0..10: "small", x: "big"));
```
```output
warm
big
```

## Effects (inferred, not mandatory)

Effects are inferred, not declared: plain functions stay plain,
nothing is mandatory, and no program is rejected by default.
`nx effects` reports a transitive summary over
`fs clock network env random process unsafe ffi io`, plus an
inferred error set from `Result<T,E>` types. Unknown callees,
calls through values, `unsafe` blocks, and extern calls are top
(all effects), never pure. The analysis is token-stream based:
imports are not followed and method calls resolve by name, so
summaries over-approximate rather than understate. See
[tooling](tooling.md) and [TOOLING.md](../../TOOLING.md).

```Nox
function double_it(x:int):int { return x+x; }
print(double_it(21));
```
```output
42
```

For this program `nx effects` reports `double_it` with
`effects=[]` and `<toplevel>` with `effects=[io]` (the `print`).

## Derive

Derive is a tool, not language syntax and not reflection: a
`// derive: eq, hash, clone, debug, json, cli` comment before a
struct/class is expanded by `nx derive` into ordinary, readable,
checked-in Nox in marked `derive:begin/end` regions of the same
file. Regeneration is byte-idempotent and `--check` fails if a
region is stale. Unsupported field types and
generic/inheriting/enum/private/recursive types are located
errors, never silently wrong code.

Fragment (labelled; run `nx derive` on the file to expand the
generated regions — before expansion, `nx derive --check`
correctly reports the output as stale):

```text
// derive: eq, hash, clone, debug
struct Point { x:int; y:int; }
```

## FFI and unsafe

`extern function` declares a C function; calls require an
`unsafe` block. Only FFI-safe shapes cross the boundary:
scalars, `string` parameters, callbacks, and structs by value
with per-target aggregate coercion; classes, closures, and
resource records are rejected. Library mode (`obj --lib`)
exports Nox functions to C as `mini_<name>`. Raw pointers, MMIO,
and inline assembly are likewise `unsafe`-only, and every
`unsafe` site is part of the audited trusted boundary (see
[security](security.md) and
[formal verification](formal-verification.md)).

```Nox
extern function puts(message:string):int;
let rc:int=0;
unsafe { rc=puts("hello from C"); }
print(rc>=0);
```
```output
hello from C
true
```

## Threads

`std/threads.nx` provides `parallel_run(count, Worker(fn))`,
which joins all workers before returning, plus mutex slots and
atomics with LLVM orderings. Thread spawn is a checked Send/Sync
boundary (below); shared mutable statics remain governed by
`--strict-threads` plus atomic/mutex access.

```Nox
import "std/threads.nx";
function work(index:int):void { }
print(parallel_run(2,Worker(work)));
```
```output
0
```

## Async

`import "std/async.nx";` adds stackful fiber tasks: each task is
a `closure once` job on its own guarded stack, spawned with
`runtime.spawn(...)` — there is no `spawn`/`go` syntax. The
default scheduler is one worker thread; an M:N pool and
preemption are opt-in/default-on as documented in
[LANGUAGE.md](../../LANGUAGE.md). Cancellation is cooperative,
a panic in a task kills the process (exit 101), and the seam is
Linux-only: Windows/macOS return `-ENOSYS` from
`async_supported()`/spawn rather than faking tasks with threads.

```Nox
import "std/async.nx";
let runtime=AsyncRuntime();
let ch=AsyncChannel<long long>(1);
let producer=runtime.spawn(closure once [copy ch:AsyncChannel<long long>] ():void { let rc=ch.send(40); let rc2=ch.send(2); });
let consumer=runtime.spawn_result(closure once [copy ch:AsyncChannel<long long>] ():long long { let a=ch.recv(); let b=ch.recv(); return a.unwrap()+b.unwrap(); });
print(runtime.run());
print(consumer.result());
```
```output
0
42
```

## Send and Sync

`Send` means ownership of a value may move to another thread or
fiber; `Sync` means a shared borrow may be used from several
threads at once. Both are compiler-known marker traits,
auto-derived from fields and element types (SEMANTICS S6.12).
The legacy `string` view is neither — use owned `String`.
Fiber spawn, channel payloads, and thread spawn require `Send`,
checked at the call site. A positive override requires
`unsafe impl Send/Sync for T;` and is listed by
`--audit-send-sync`; the compiler cannot verify it. This is a
thread-safety type proof for those boundaries, not a claim of
Rust-class safety overall: there are no lifetime-parameterized
borrows crossing threads, no guard types, and a trap still
kills the process.

```Nox
import "std/sync.nx";
let counter=atomic_long_new(42);
let shared=assert_sync<AtomicLong>(counter);
print(shared.load());
shared.close();
```
```output
42
```

## Modules and packages

`import "path.nx";` pulls a sibling module, `import "std:name";`
a standard module, and `import "pkg:name" as n;` a declared
dependency. Packages are described by `nix.toml` and pinned by a
format-2 `nix.lock` with content hashes; a local registry with
signed envelopes exists, but no public registry or domain exists
yet. See the [standard library](stdlib.md) page and
[PACKAGES.md](../../PACKAGES.md).
