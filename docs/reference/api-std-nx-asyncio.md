# `std/nx/asyncio.nx`

Import: `import "std/nx/asyncio.nx";` (or the `std:` form where documented in STDLIB.md/NUI.md/WEB.md).

Declarations: 7 top-level, 24 methods.

- `function asyncio_PENDING` — `function asyncio_PENDING():long long {return 0;}`
- `function asyncio_DONE` — `function asyncio_DONE():long long {return 1;}`
- `function asyncio_CANCELLED` — `function asyncio_CANCELLED():long long {return 2;}`
- `function asyncio_FAILED` — `function asyncio_FAILED():long long {return 3;}`
- `class PyEventLoop` — `class PyEventLoop {`
- `function asyncio_noop` — `function asyncio_noop(index:long long):void {}`
- `function asyncio_new_event_loop` — `function asyncio_new_event_loop():PyEventLoop {`

## Methods

- `close():void`
- `is_closed():bool`
- `stop():void`
- `time_ms():long long`
- `create_future():long long`
- `future_done(id:long long):bool`
- `future_state(id:long long):long long`
- `future_cancelled(id:long long):bool`
- `future_set_result(id:long long,value:long long):bool`
- `future_set_text(id:long long,text:String):bool`
- `future_set_exception(id:long long,error:long long):bool`
- `future_cancel(id:long long):bool`
- `future_result(id:long long):Result<long long,int>`
- `future_text(id:long long):Result<String,int>`
- `call_soon(cb:PyThreadTarget,index:long long):void`
- `call_later_ms(delay_ms:long long,cb:PyThreadTarget, index:long long):void`
- `sleep_ms(delay_ms:long long):long long`
- `add_reader(fd:long long,cb:PyThreadTarget, index:long long):Result<long long,int>`
- `remove_reader(fd:long long):bool`
- `create_task(target:PyThreadTarget, index:long long):Result<long long,int>`
- `run_once(timeout_ms:long long):Result<long long,int>`
- `run_forever():Result<long long,int>`
- `run_until_complete(id:long long, timeout_ms:long long):Result<long long,int>`
- `gather(ids:Vector<long long>):long long`
