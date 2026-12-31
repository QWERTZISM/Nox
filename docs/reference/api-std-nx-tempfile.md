# `std/nx/tempfile.nx`

Import: `import "std/nx/tempfile.nx";` (or the `std:` form where documented in STDLIB.md/NUI.md/WEB.md).

Declarations: 7 top-level, 6 methods.

- `function tempfile_gettempdir` — `function tempfile_gettempdir():String {`
- `function tempfile_mkstemp` — `function tempfile_mkstemp(prefix:string,suffix:string, dir:string):Result<String,int> {`
- `function tempfile_mkdtemp` — `function tempfile_mkdtemp(prefix:string, dir:string):Result<String,int> {`
- `class PyNamedTemporaryFile` — `class PyNamedTemporaryFile {`
- `function tempfile_named_temporary_file` — `function tempfile_named_temporary_file(prefix:string,suffix:string, dir:string, delete_on_close:bool):Result<PyNamedTemporaryFile,int> {`
- `class PyTemporaryDirectory` — `class PyTemporaryDirectory {`
- `function tempfile_temporary_directory` — `function tempfile_temporary_directory(prefix:string, dir:string):Result<PyTemporaryDirectory,int> {`

## Methods

- `name():String`
- `write(data:String):Result<long long,int>`
- `read():Result<String,int>`
- `close():void`
- `name():String`
- `cleanup():Result<long long,int>`
