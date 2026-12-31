# `std/nx/tarfile.nx`

Import: `import "std/nx/tarfile.nx";` (or the `std:` form where documented in STDLIB.md/NUI.md/WEB.md).

Declarations: 8 top-level, 13 methods.

- `class PyTarInfo` — `class PyTarInfo {`
- `function pyi2_tar_octal` — `function pyi2_tar_octal(value:long long,width:long long):String {`
- `function pyi2_tar_parse_octal` — `function pyi2_tar_parse_octal(data:String,at:long long, width:long long):long long {`
- `function pyi2_tar_field` — `function pyi2_tar_field(data:String,at:long long, width:long long):String {`
- `class PyTarWriter` — `class PyTarWriter {`
- `class PyTarReader` — `class PyTarReader {`
- `function tarfile_open_bytes` — `function tarfile_open_bytes(data:String):Result<PyTarReader,int> {`
- `function tarfile_open_file` — `function tarfile_open_file(path:string, gzip_layer:bool):Result<PyTarReader,int> {`

## Methods

- `clone():PyTarInfo`
- `is_dir():bool`
- `is_file():bool`
- `is_symlink():bool`
- `add_bytes(name:string,data:String,mode:long long, mtime:long long):void`
- `add_dir(name:string,mode:long long, mtime:long long):void`
- `add_symlink(name:string,target:string, mtime:long long):void`
- `add_file(path:string,arcname:string):Result<long long,int>`
- `to_bytes():Result<String,int>`
- `write_to_file(path:string, gzip_layer:bool):Result<long long,int>`
- `getnames():Vector<String>`
- `getmembers():Vector<PyTarInfo>`
- `extractfile(name:string):Result<String,int>`
