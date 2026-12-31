# `std/nx/contextlib.nx`

Import: `import "std/nx/contextlib.nx";` (or the `std:` form where documented in STDLIB.md/NUI.md/WEB.md).

Declarations: 12 top-level, 28 methods.

- `class PySuppress` — `class PySuppress {`
- `function contextlib_suppress` — `function contextlib_suppress(codes:Vector<long long>):PySuppress {`
- `function contextlib_suppressed` — `function contextlib_suppressed<T>(result:Result<T,int>,codes:Vector<long long>,fallback:T):Result<T,int> {`
- `function contextlib_suppressed_i64` — `function contextlib_suppressed_i64(result:Result<long long,int>,codes:Vector<long long>):Result<long long,int> {`
- `class PyClosing` — `class PyClosing {`
- `function contextlib_closing` — `function contextlib_closing(resource_name:string):PyClosing {`
- `class PyNullContext` — `class PyNullContext {`
- `function contextlib_nullcontext` — `function contextlib_nullcontext(enter_result:string):PyNullContext {`
- `class PyExitStack` — `class PyExitStack {`
- `function contextlib_exit_stack` — `function contextlib_exit_stack():PyExitStack {return PyExitStack();}`
- `class PyRedirectBuffer` — `class PyRedirectBuffer {`
- `function contextlib_redirect_buffer` — `function contextlib_redirect_buffer():PyRedirectBuffer {`

## Methods

- `clone():PySuppress`
- `enter():void`
- `is_entered():bool`
- `should_suppress(code:long long):bool`
- `exit(code:long long):Result<long long,int>`
- `clone():PyClosing`
- `enter():String`
- `close():bool`
- `exit():bool`
- `is_closed():bool`
- `name():String`
- `clone():PyNullContext`
- `enter():String`
- `exit():long long`
- `clone():PyExitStack`
- `push(name:string):Result<long long,int>`
- `enter_closing(resource_name:string):Result<String,int>`
- `length():long long`
- `is_closed():bool`
- `close_all():Vector<String>`
- `pop_all():PyExitStack`
- `clone():PyRedirectBuffer`
- `enter():void`
- `exit():String`
- `is_active():bool`
- `write(text:string):void`
- `getvalue():String`
- `clear():void`
