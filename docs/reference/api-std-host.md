# `std/host.nx`

Import: `import "std/host.nx";` (or the `std:` form where documented in STDLIB.md/NUI.md/WEB.md).

Declarations: 13 top-level, 0 methods.

- `function host_result` — `function host_result(n:int):string {`
- `function path_kind` — `function path_kind(path:string):int {unsafe {return nx_kind(path);}}`
- `function real_path` — `function real_path(path:string):string {unsafe {return host_result(nx_real(path));}}`
- `function executable_dir` — `function executable_dir():string {unsafe {return host_result(nx_home());}}`
- `function temp_dir` — `function temp_dir(base:string):string {unsafe {return host_result(nx_temp(base));}}`
- `function list_dir` — `function list_dir(path:string):Result<string,int> {`
- `function sha256` — `function sha256(text:string):string {unsafe {return host_result(nx_sha(text));}}`
- `function sha256_file` — `function sha256_file(path:string):string {unsafe {return host_result(nx_file_sha(path));}}`
- `function process_start` — `function process_start(path:string):bool {unsafe {nx_clear();return nx_arg(path)==0;}}`
- `function process_arg` — `function process_arg(value:string):bool {unsafe {return nx_arg(value)==0;}}`
- `function process_run` — `function process_run():int {unsafe {return nx_execute();}}`
- `function process_cancel` — `function process_cancel():void {unsafe {nx_clear();}}`
- `function process_run_in` — `function process_run_in(dir:string,capture:string):int {`
