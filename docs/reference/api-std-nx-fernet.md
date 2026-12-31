# `std/nx/fernet.nx`

Import: `import "std/nx/fernet.nx";` (or the `std:` form where documented in STDLIB.md/NUI.md/WEB.md).

Declarations: 10 top-level, 0 methods.

- `function pyi3f_parse_key` — `function pyi3f_parse_key(key_b64:string):Result<String,int> {`
- `function fernet_generate_key` — `function fernet_generate_key():Result<String,int> {`
- `function fernet_encrypt` — `function fernet_encrypt(key_b64:string,plaintext:String, timestamp:long long,iv:String):Result<String,int> {`
- `function fernet_encrypt_now` — `function fernet_encrypt_now(key_b64:string,plaintext:String) :Result<String,int> {`
- `function pyi3f_decode_token` — `function pyi3f_decode_token(token:string):Result<String,int> {`
- `function pyi3f_timestamp` — `function pyi3f_timestamp(raw:String):Result<long long,int> {`
- `function fernet_extract_timestamp` — `function fernet_extract_timestamp(token:string) :Result<long long,int> {`
- `function pyi3f_decrypt` — `function pyi3f_decrypt(key_b64:string,token:string,ttl:long long, now:long long,check_ttl:bool):Result<String,int> {`
- `function fernet_decrypt` — `function fernet_decrypt(key_b64:string,token:string) :Result<String,int> {`
- `function fernet_decrypt_ttl` — `function fernet_decrypt_ttl(key_b64:string,token:string, ttl:long long,now:long long):Result<String,int> {`
