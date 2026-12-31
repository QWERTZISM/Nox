# `std/nx/shutil.nx`

Import: `import "std/nx/shutil.nx";` (or the `std:` form where documented in STDLIB.md/NUI.md/WEB.md).

Declarations: 13 top-level, 0 methods.

- `class PyDiskUsage` — `class PyDiskUsage {`
- `function shutil_copyfile` — `function shutil_copyfile(src:string,dst:string):Result<long long,int> {`
- `function shutil_copymode` — `function shutil_copymode(src:string,dst:string):Result<long long,int> {`
- `function shutil_copystat` — `function shutil_copystat(src:string,dst:string):Result<long long,int> {`
- `function shutil_copy` — `function shutil_copy(src:string,dst:string):Result<String,int> {`
- `function shutil_copy2` — `function shutil_copy2(src:string,dst:string):Result<String,int> {`
- `function shutil_rmtree` — `function shutil_rmtree(path:string):Result<long long,int> {`
- `function shutil_copytree` — `function shutil_copytree(src:string,dst:string):Result<String,int> {`
- `function shutil_move` — `function shutil_move(src:string,dst:string):Result<String,int> {`
- `function shutil_disk_usage` — `function shutil_disk_usage(path:string):Result<PyDiskUsage,int> {`
- `function shutil_which` — `function shutil_which(name:string):Option<String> {`
- `function pyi2_collect_tree` — `function pyi2_collect_tree(root:string):Result<Vector<Vector<String>>,int> {`
- `function shutil_make_archive` — `function shutil_make_archive(base_name:string,format:string, root_dir:string):Result<String,int> {`
