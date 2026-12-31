# `std/testing_bench.nx`

Import: `import "std/testing_bench.nx";` (or the `std:` form where documented in STDLIB.md/NUI.md/WEB.md).

Declarations: 10 top-level, 21 methods.

- `class BenchState` — `class BenchState {`
- `class BenchB` — `class BenchB {`
- `closure send BenchBody` — `closure send BenchBody(b:BenchB):long long;`
- `class BenchCase` — `class BenchCase {`
- `function bench_box_body` — `function bench_box_body(body:BenchBody):Option<BenchBody> {`
- `class BenchResult` — `class BenchResult {`
- `function bench_format_fixed` — `function bench_format_fixed(value:double, decimals:long long):String {`
- `function bench_format_ns` — `function bench_format_ns(ns:double):String {`
- `function bench_round_up` — `function bench_round_up(n:long long):long long {`
- `class BenchRunner` — `class BenchRunner {`

## Methods

- `clone():BenchB`
- `name():String`
- `take_state():BenchState`
- `put_state(state:BenchState):void`
- `n():long long`
- `set_bytes(bytes:long long):void`
- `reset_timer():void`
- `start_timer():void`
- `stop_timer():void`
- `skip(message:string):bool`
- `fatal(message:string):bool`
- `error(message:string):void`
- `take_body():BenchBody`
- `line(procs:long long):String`
- `add(name:string,body:BenchBody):void`
- `set_benchtime_ms(ms:long long):void`
- `set_max_n(n:long long):void`
- `set_verbose(verbose:bool):void`
- `run():String`
- `run_quiet():String`
- `run_one(case_value:BenchCase):BenchResult`
