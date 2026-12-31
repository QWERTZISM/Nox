# `std/nx/pathlib.nx`

Import: `import "std/nx/pathlib.nx";` (or the `std:` form where documented in STDLIB.md/NUI.md/WEB.md).

Declarations: 4 top-level, 26 methods.

- `class PyPath` — `class PyPath {`
- `function pathlib_path` — `function pathlib_path(text:string):PyPath {return PyPath(text);}`
- `function pathlib_cwd` — `function pathlib_cwd():Result<PyPath,int> {`
- `function pathlib_home` — `function pathlib_home():PyPath {`

## Methods

- `from_owned(text:String):PyPath`
- `clone():PyPath`
- `to_string():string`
- `as_string():String`
- `name():String`
- `stem():String`
- `suffix():String`
- `parent():PyPath`
- `join(other:string):PyPath`
- `with_name(name:string):PyPath`
- `with_suffix(suffix:string):PyPath`
- `is_absolute():bool`
- `exists():bool`
- `is_file():bool`
- `is_dir():bool`
- `absolute():PyPath`
- `read_text():Result<String,int>`
- `read_bytes():Result<String,int>`
- `write_text(text:string):Result<long long,int>`
- `write_bytes(data:String):Result<long long,int>`
- `mkdir(parents:bool):Result<long long,int>`
- `unlink():Result<long long,int>`
- `rmdir():Result<long long,int>`
- `rename(target:string):Result<long long,int>`
- `iterdir():Result<Vector<PyPath>,int>`
- `stat():Result<PyStat,int>`
