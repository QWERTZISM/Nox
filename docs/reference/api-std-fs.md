# `std/fs.nx`

Import: `import "std/fs.nx";` (or the `std:` form where documented in STDLIB.md/NUI.md/WEB.md).

Declarations: 7 top-level, 0 methods.

- `function path_exists` — `function path_exists(path:string):bool {unsafe {return access(path,0)==0;}}`
- `function make_dir` — `function make_dir(path:string):bool {unsafe {return mkdir(path,448)==0;}}`
- `function remove_dir` — `function remove_dir(path:string):bool {unsafe {return rmdir(path)==0;}}`
- `function remove_file` — `function remove_file(path:string):bool {unsafe {return unlink(path)==0;}}`
- `function rename_path` — `function rename_path(src:string,dst:string):bool {unsafe {return rename(src,dst)==0;}}`
- `function read_text` — `function read_text(path:string,limit:long long):Result<string,int> {`
- `function write_text` — `function write_text(path:string,text:string):Result<long long,int> {`
