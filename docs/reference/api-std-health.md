# `std/health.nx`

Import: `import "std/health.nx";` (or the `std:` form where documented in STDLIB.md/NUI.md/WEB.md).

Declarations: 31 top-level, 13 methods.

- `function health_UP` — `function health_UP():long long {return 0;}`
- `function health_DOWN` — `function health_DOWN():long long {return 1;}`
- `function health_DEGRADED` — `function health_DEGRADED():long long {return 2;}`
- `function health_UNKNOWN` — `function health_UNKNOWN():long long {return 3;}`
- `function health_LIVE` — `function health_LIVE():long long {return 1;}`
- `function health_READY` — `function health_READY():long long {return 2;}`
- `function health_STARTUP` — `function health_STARTUP():long long {return 4;}`
- `function health_status_name` — `function health_status_name(status:long long):string {`
- `class HealthReport` — `class HealthReport {`
- `class HealthRegistry` — `class HealthRegistry {`
- `class HealthGlobal` — `class HealthGlobal {`
- `function healthi_atomic_add` — `function healthi_atomic_add(addr:long long, delta:long long):long long {`
- `function healthi_atomic_store` — `function healthi_atomic_store(addr:long long,value:long long):void {`
- `function healthi_slot_addr` — `function healthi_slot_addr():long long {`
- `function healthi_lock_addr` — `function healthi_lock_addr():long long {`
- `function healthi_slot_load` — `function healthi_slot_load():long long {`
- `function healthi_slot_store` — `function healthi_slot_store(value:long long):void {`
- `function healthi_lock_id` — `function healthi_lock_id():long long {`
- `function healthi_lock_reset` — `function healthi_lock_reset():void {`
- `function healthi_lock` — `function healthi_lock():void {`
- `function healthi_unlock` — `function healthi_unlock():void {`
- `function healthi_box_new` — `function healthi_box_new(value:HealthGlobal):long long {`
- `function healthi_global_take` — `function healthi_global_take():HealthGlobal {`
- `function healthi_global_put` — `function healthi_global_put(value:HealthGlobal):void {`
- `function health_shutdown_global` — `function health_shutdown_global():void {`
- `function health_default_register` — `function health_default_register(name:string,kinds:long long, critical:bool):void {`
- `function health_default_set_status` — `function health_default_set_status(name:string, status:long long, detail:string):Result<long long,int> {`
- `function health_default_set_ready` — `function health_default_set_ready(ready:bool):void {`
- `function health_default_set_live` — `function health_default_set_live(live:bool):void {`
- `function health_default_set_started` — `function health_default_set_started(started:bool):void {`
- `function health_default_evaluate` — `function health_default_evaluate( probe_kind:long long):HealthReport {`

## Methods

- `find(name:string):long long`
- `register(name:string,kinds:long long, critical:bool):void`
- `set_status(name:string,status:long long, detail:string):Result<long long,int>`
- `set_up(name:string, detail:string):Result<long long,int>`
- `set_down(name:string, detail:string):Result<long long,int>`
- `remove(name:string):bool`
- `check_status( name:string):Option<long long>`
- `set_live(live:bool):void`
- `set_ready(ready:bool):void`
- `set_started(started:bool):void`
- `probe_tcp(name:string,host:string, port:long long,timeout_ms:long long):bool`
- `evaluate( probe_kind:long long):HealthReport`
- `render_json(probe_kind:long long, status:long long):String`
