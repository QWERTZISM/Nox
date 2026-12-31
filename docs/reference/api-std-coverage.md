# `std/coverage.nx`

Import: `import "std/coverage.nx";` (or the `std:` form where documented in STDLIB.md/NUI.md/WEB.md).

Declarations: 28 top-level, 19 methods.

- `function cover_KIND_LINE` — `function cover_KIND_LINE():long long {return 0;}`
- `function cover_KIND_BRANCH` — `function cover_KIND_BRANCH():long long {return 1;}`
- `class CoverRegistry` — `class CoverRegistry {`
- `function cover_percent_text` — `function cover_percent_text(hit:long long, total:long long):String {`
- `class CoverGlobal` — `class CoverGlobal {`
- `function coveri_atomic_add` — `function coveri_atomic_add(addr:long long, delta:long long):long long {`
- `function coveri_atomic_store` — `function coveri_atomic_store(addr:long long, value:long long):void {`
- `function coveri_slot_addr` — `function coveri_slot_addr():long long {`
- `function coveri_lock_addr` — `function coveri_lock_addr():long long {`
- `function coveri_slot_load` — `function coveri_slot_load():long long {`
- `function coveri_slot_store` — `function coveri_slot_store(value:long long):void {`
- `function coveri_lock_id` — `function coveri_lock_id():long long {`
- `function coveri_lock` — `function coveri_lock():void {`
- `function coveri_unlock` — `function coveri_unlock():void {`
- `function coveri_box_new` — `function coveri_box_new(value:CoverGlobal):long long {`
- `function coveri_global_take` — `function coveri_global_take():CoverGlobal {`
- `function coveri_global_put` — `function coveri_global_put(value:CoverGlobal):void {`
- `function cover_shutdown_global` — `function cover_shutdown_global():void {`
- `function cover_register_line` — `function cover_register_line(file:string,line:long long):void {`
- `function cover_register_branch` — `function cover_register_branch(file:string,line:long long, arm:string):void {`
- `function cover_line` — `function cover_line(file:string,line:long long):void {`
- `function cover_branch` — `function cover_branch(file:string,line:long long, arm:string):void {`
- `function cover_snapshot` — `function cover_snapshot():CoverRegistry {`
- `function cover_covered_points` — `function cover_covered_points():long long {`
- `function cover_report` — `function cover_report():String {`
- `function cover_profile_text` — `function cover_profile_text():String {`
- `function cover_reset` — `function cover_reset():void {`
- `function cover_write_profile` — `function cover_write_profile(path:string):Result<long long,int> {`

## Methods

- `find(file:string,line:long long, kind:long long,arm:string):long long`
- `register(file:string,line:long long, kind:long long,arm:string):long long`
- `register_line(file:string, line:long long):long long`
- `register_branch(file:string,line:long long, arm:string):long long`
- `hit(file:string,line:long long, kind:long long,arm:string):void`
- `hit_line(file:string,line:long long):void`
- `hit_branch(file:string,line:long long, arm:string):void`
- `point_count():long long`
- `covered_count(kind:long long):long long`
- `total_count(kind:long long):long long`
- `percent(kind:long long):double`
- `line_percent():double`
- `branch_percent():double`
- `reset():void`
- `clear():void`
- `merge(other:CoverRegistry):void`
- `clone():CoverRegistry`
- `profile_text():String`
- `report():String`
