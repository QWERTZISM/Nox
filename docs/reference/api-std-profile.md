# `std/profile.nx`

Import: `import "std/profile.nx";` (or the `std:` form where documented in STDLIB.md/NUI.md/WEB.md).

Declarations: 50 top-level, 5 methods.

- `function profile_cpu_start` — `function profile_cpu_start(hz:long long):int {`
- `function profile_cpu_stop` — `function profile_cpu_stop():String {`
- `function profile_cpu_samples` — `function profile_cpu_samples():long long {`
- `function profile_cpu_text` — `function profile_cpu_text():String {`
- `function profile_cpu_folded` — `function profile_cpu_folded():String {`
- `function profile_cpu_proto` — `function profile_cpu_proto():String {`
- `function profile_heap_start` — `function profile_heap_start(rate:long long):int {`
- `function profile_heap_stop` — `function profile_heap_stop():String {`
- `function profile_heap_enabled` — `function profile_heap_enabled():bool {`
- `function profile_heap_text` — `function profile_heap_text():String {`
- `function profile_heap_folded` — `function profile_heap_folded():String {`
- `function profile_heap_proto` — `function profile_heap_proto():String {`
- `function profile_alloc_count` — `function profile_alloc_count():long long {`
- `function profile_alloc_bytes` — `function profile_alloc_bytes():long long {`
- `function profile_block_start` — `function profile_block_start(min_ns:long long):int {`
- `function profile_block_stop` — `function profile_block_stop():String {`
- `function profile_block_enabled` — `function profile_block_enabled():bool {`
- `function profile_block_text` — `function profile_block_text():String {`
- `function profile_block_folded` — `function profile_block_folded():String {`
- `function profile_block_proto` — `function profile_block_proto():String {`
- `function profile_mutex_text` — `function profile_mutex_text():String {`
- `function profile_mutex_folded` — `function profile_mutex_folded():String {`
- `function profile_mutex_proto` — `function profile_mutex_proto():String {`
- `function profile_fibers` — `function profile_fibers():String {`
- `function profile_fibers_folded` — `function profile_fibers_folded():String {`
- `function profile_threads_folded` — `function profile_threads_folded():String {`
- `function profile_threads` — `function profile_threads():String {`
- `function profile_stats` — `function profile_stats():String {`
- `function profile_fibers_proto` — `function profile_fibers_proto():String {`
- `function profile_threadcreate_text` — `function profile_threadcreate_text():String {`
- `function profile_threadcreate_folded` — `function profile_threadcreate_folded():String {`
- `function profile_threadcreate_proto` — `function profile_threadcreate_proto():String {`
- `function profile_threadcreate_count` — `function profile_threadcreate_count():long long {`
- `function profile_threadcreate_reset` — `function profile_threadcreate_reset():int {`
- `function profile_delta_begin` — `function profile_delta_begin(kind:long long):int {`
- `function profile_delta_proto` — `function profile_delta_proto():String {`
- `function profile_delta_folded` — `function profile_delta_folded():String {`
- `function profile_delta_text` — `function profile_delta_text():String {`
- `function profile_symbol` — `function profile_symbol(pc:long long):String {`
- `function profile_write` — `function profile_write(path:string,data:String):int {`
- `function profile_snapshot` — `function profile_snapshot(dir:string):long long {`
- `class FlameTree` — `class FlameTree {`
- `function profilei_parse_folded` — `function profilei_parse_folded(folded:String):FlameTree {`
- `function profilei_truncate` — `function profilei_truncate(text:string, chars:long long):string {`
- `function profilei_escape` — `function profilei_escape(text:string):String {`
- `function profilei_tenths` — `function profilei_tenths(value:long long):String {`
- `function profilei_color` — `function profilei_color(name:string):String {`
- `class FlameRender` — `class FlameRender {`
- `function profile_flame_svg` — `function profile_flame_svg(folded:String,title:string):String {`
- `function profile_flame_html` — `function profile_flame_html(folded:String,title:string):String {`

## Methods

- `seed_root():void`
- `add_stack(frames:Vector<string>, value:long long):void`
- `add_line(line:String):void`
- `finish():String`
- `render_node(node:long long, x_tenths:long long):void`
