# `std/nx/hkdf.nx`

Import: `import "std/nx/hkdf.nx";` (or the `std:` form where documented in STDLIB.md/NUI.md/WEB.md).

Declarations: 3 top-level, 0 methods.

- `function hkdf_extract` — `function hkdf_extract(salt:String,ikm:String):String {`
- `function hkdf_expand` — `function hkdf_expand(prk:String,info:String,length:long long) :Result<String,int> {`
- `function hkdf_sha256` — `function hkdf_sha256(salt:String,ikm:String,info:String, length:long long):Result<String,int> {`
