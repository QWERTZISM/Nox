# `std/nx/zipfile.nx`

Import: `import "std/nx/zipfile.nx";` (or the `std:` form where documented in STDLIB.md/NUI.md/WEB.md).

Declarations: 8 top-level, 12 methods.

- `function zipfile_ZIP_STORED` — `function zipfile_ZIP_STORED():long long {return 0;}`
- `function zipfile_ZIP_DEFLATED` — `function zipfile_ZIP_DEFLATED():long long {return 8;}`
- `class PyZipInfo` — `class PyZipInfo {`
- `class PyZipWriter` — `class PyZipWriter {`
- `class PyZipReader` — `class PyZipReader {`
- `function zipfile_open_bytes` — `function zipfile_open_bytes(data:String):Result<PyZipReader,int> {`
- `function zipfile_open_file` — `function zipfile_open_file(path:string):Result<PyZipReader,int> {`
- `function zipfile_is_zipfile_bytes` — `function zipfile_is_zipfile_bytes(data:String):bool {`

## Methods

- `clone():PyZipInfo`
- `is_dir():bool`
- `writestr(name:string,data:String, compress_type:long long):void`
- `write_file(path:string,arcname:string, compress_type:long long):Result<long long,int>`
- `namelist():Vector<String>`
- `to_bytes():Result<String,int>`
- `write_to_file(path:string):Result<long long,int>`
- `namelist():Vector<String>`
- `infolist():Vector<PyZipInfo>`
- `read(name:string):Result<String,int>`
- `testzip():Option<String>`
- `extract(name:string, dest_path:string):Result<long long,int>`
