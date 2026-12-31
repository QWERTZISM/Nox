# `std/nx/hashlib.nx`

Import: `import "std/nx/hashlib.nx";` (or the `std:` form where documented in STDLIB.md/NUI.md/WEB.md).

Declarations: 27 top-level, 10 methods.

- `function pyi_sha512_k` — `function pyi_sha512_k(i:long long):PyU64 {`
- `function pyi_md5_k` — `function pyi_md5_k(i:long long):unsigned long long {`
- `class PySha256State` — `class PySha256State {`
- `function pyi_sha256_iv` — `function pyi_sha256_iv():PySha256State {`
- `function pyi_sha256_digest` — `function pyi_sha256_digest(data:String):String {`
- `function pyi_sha256_digest_from` — `function pyi_sha256_digest_from(state:PySha256State,data:String, prefix_len:long long):String {`
- `function pyi_sha512_digest` — `function pyi_sha512_digest(data:String):String {`
- `function pyi_sha1_digest` — `function pyi_sha1_digest(data:String):String {`
- `function pyi_md5_shift` — `function pyi_md5_shift(i:long long):unsigned long long {`
- `function pyi_md5_digest` — `function pyi_md5_digest(data:String):String {`
- `function pyi_hex_of` — `function pyi_hex_of(data:String):String {`
- `function hashlib_sha256` — `function hashlib_sha256(data:String):String {return pyi_sha256_digest(move data);}`
- `function hashlib_sha512` — `function hashlib_sha512(data:String):String {return pyi_sha512_digest(move data);}`
- `function hashlib_sha1` — `function hashlib_sha1(data:String):String {return pyi_sha1_digest(move data);}`
- `function hashlib_md5` — `function hashlib_md5(data:String):String {return pyi_md5_digest(move data);}`
- `function hashlib_sha256_hex` — `function hashlib_sha256_hex(data:String):String {`
- `function hashlib_sha512_hex` — `function hashlib_sha512_hex(data:String):String {`
- `function hashlib_sha1_hex` — `function hashlib_sha1_hex(data:String):String {`
- `function hashlib_md5_hex` — `function hashlib_md5_hex(data:String):String {`
- `class PyHash` — `class PyHash {`
- `function hashlib_new` — `function hashlib_new(name:string):Result<PyHash,int> {`
- `function pyi_hmac_key` — `function pyi_hmac_key(key:String):String {`
- `function pyi_hmac_state` — `function pyi_hmac_state(key:String,xor_byte:unsigned char):PySha256State {`
- `function hashlib_hmac_sha256` — `function hashlib_hmac_sha256(key:String,message:String):String {`
- `function hashlib_hmac_sha256_hex` — `function hashlib_hmac_sha256_hex(key:String,message:String):String {`
- `function pyi_pbkdf2_rounds` — `function pyi_pbkdf2_rounds(inner:PySha256State,outer:PySha256State, u:String,remaining:long long):String {`
- `function hashlib_pbkdf2_hmac_sha256` — `function hashlib_pbkdf2_hmac_sha256(password:String,salt:String,iterations:long long,dklen:long long):Result<String,int> {`

## Methods

- `clone():PySha256State`
- `compress(data:String,offset:long long):void`
- `compress_blocks(data:String, offset:long long,blocks:long long):void`
- `output():String`
- `finish(tail:String,total_len:long long):String`
- `update(data:String):void`
- `digest():String`
- `hexdigest():String`
- `digest_size():long long`
- `block_size():long long`
