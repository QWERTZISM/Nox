# `std/testing_fakes.nx`

Import: `import "std/testing_fakes.nx";` (or the `std:` form where documented in STDLIB.md/NUI.md/WEB.md).

Declarations: 8 top-level, 46 methods.

- `closure FakeNetworkHandler` — `closure FakeNetworkHandler(request:String):String;`
- `function fake_ENOENT` — `function fake_ENOENT():int {return 2;}`
- `function fake_EINVAL` — `function fake_EINVAL():int {return 22;}`
- `function fake_ENOSPC` — `function fake_ENOSPC():int {return 28;}`
- `function fake_ECONNREFUSED` — `function fake_ECONNREFUSED():int {return 111;}`
- `class MemFs` — `class MemFs {`
- `class FakeClock` — `class FakeClock {`
- `class FakeNetwork` — `class FakeNetwork {`

## Methods

- `count():long long`
- `is_empty():bool`
- `total_bytes():long long`
- `set_max_files(limit:long long) :Result<long long,int>`
- `exists(path:string):bool`
- `write(path:string,contents:String) :Result<long long,int>`
- `write_text(path:string,text:string) :Result<long long,int>`
- `append(path:string,contents:String) :Result<long long,int>`
- `append_text(path:string,text:string) :Result<long long,int>`
- `read(path:string) :Result<String,int>`
- `size(path:string) :Result<long long,int>`
- `remove(path:string) :Result<long long,int>`
- `rename(src:string,dst:string) :Result<long long,int>`
- `list():Vector<String>`
- `list_prefix(prefix:string) :Vector<String>`
- `clone():MemFs`
- `clear():void`
- `starting_at(ns:long long) :FakeClock`
- `now_ns():long long`
- `monotonic_ns():long long`
- `now_ms():long long`
- `now_seconds():double`
- `advance_ns(delta:long long) :Result<long long,int>`
- `advance_ms(delta:long long) :Result<long long,int>`
- `advance_seconds(seconds:double) :Result<long long,int>`
- `set_ns(value:long long) :Result<long long,int>`
- `set_ms(value:long long) :Result<long long,int>`
- `sleep_ns(delta:long long) :Result<long long,int>`
- `sleep_seconds(seconds:double) :Result<long long,int>`
- `elapsed_ns(since:long long) :long long`
- `route_count():long long`
- `pending():long long`
- `request_count():long long`
- `register_response(prefix:string, response:String):void`
- `register_text(prefix:string, response:string):void`
- `queue_response(response:String):void`
- `queue_text(response:string):void`
- `set_handler( handler:FakeNetworkHandler):void`
- `clear_handler():void`
- `fail_next(code:int):void`
- `send(request:String) :Result<String,int>`
- `send_text(request:string) :Result<String,int>`
- `request_at(index:long long) :Result<String,int>`
- `last_request() :Result<String,int>`
- `clear_requests():void`
- `reset():void`
