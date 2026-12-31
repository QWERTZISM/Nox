# `std/nx/hmac.nx`

Import: `import "std/nx/hmac.nx";` (or the `std:` form where documented in STDLIB.md/NUI.md/WEB.md).

Declarations: 7 top-level, 0 methods.

- `function pyi2_hash_block_size` — `function pyi2_hash_block_size(name:string):long long {`
- `function pyi2_hash_digest` — `function pyi2_hash_digest(name:string,data:String):Result<String,int> {`
- `function hmac_new` — `function hmac_new(key:String,message:String,digest_name:string):Result<String,int> {`
- `function hmac_hexdigest` — `function hmac_hexdigest(key:String,message:String,digest_name:string):Result<String,int> {`
- `function hmac_digest` — `function hmac_digest(key:String,message:String,digest_name:string):Result<String,int> {`
- `function hmac_compare_digest` — `function hmac_compare_digest(a:String,b:String):bool {`
- `function hmac_compare_digest_text` — `function hmac_compare_digest_text(a:string,b:string):bool {`
