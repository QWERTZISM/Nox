# `std/nx/secrets.nx`

Import: `import "std/nx/secrets.nx";` (or the `std:` form where documented in STDLIB.md/NUI.md/WEB.md).

Declarations: 7 top-level, 0 methods.

- `function secrets_token_bytes` — `function secrets_token_bytes(count:long long):Result<String,int> {`
- `function secrets_token_hex` — `function secrets_token_hex(count:long long):Result<String,int> {`
- `function secrets_token_urlsafe` — `function secrets_token_urlsafe(count:long long):Result<String,int> {`
- `function secrets_randbelow` — `function secrets_randbelow(n:long long):Result<long long,int> {`
- `function secrets_randbits` — `function secrets_randbits(k:long long):Result<unsigned long long,int> {`
- `function secrets_choice_index` — `function secrets_choice_index(length:long long):Result<long long,int> {`
- `function secrets_compare_digest` — `function secrets_compare_digest(a:String,b:String):bool {`
