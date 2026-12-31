# `std/atomic_write.nx`

Import: `import "std/atomic_write.nx";` (or the `std:` form where documented in STDLIB.md/NUI.md/WEB.md).

Declarations: 9 top-level, 0 methods.

- `function aw_out_string` — `function aw_out_string():String {`
- `function aw_dir_of` — `function aw_dir_of(path:string):String {`
- `function aw_base_of` — `function aw_base_of(path:string):String {`
- `function aw_errno` — `function aw_errno():int {`
- `function atomic_fsync_dir` — `function atomic_fsync_dir(dir:string):Result<long long,int> {`
- `function aw_cleanup` — `function aw_cleanup(temp:string):void {`
- `function atomic_write_bytes` — `function atomic_write_bytes(path:string,data:String, mode:long long):Result<long long,int> {`
- `function atomic_write_preserve` — `function atomic_write_preserve(path:string, data:String):Result<long long,int> {`
- `function atomic_write_text` — `function atomic_write_text(path:string,text:string, mode:long long):Result<long long,int> {`
