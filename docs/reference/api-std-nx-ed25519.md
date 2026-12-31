# `std/nx/ed25519.nx`

Import: `import "std/nx/ed25519.nx";` (or the `std:` form where documented in STDLIB.md/NUI.md/WEB.md).

Declarations: 14 top-level, 10 methods.

- `function ed25519_order` — `function ed25519_order():Vector<long long> {`
- `class EdPoint` — `class EdPoint {`
- `class EdContext` — `class EdContext {`
- `function ed25519_context` — `function ed25519_context():Result<EdContext,int> {`
- `function edi_decode_point` — `function edi_decode_point(ctx:EdContext,encoded:String) :Result<EdPoint,int> {`
- `class EdKeyPair` — `class EdKeyPair {`
- `function edi_clamped_scalar` — `function edi_clamped_scalar(hash:String):Vector<long long> {`
- `function ed25519_public_from_seed` — `function ed25519_public_from_seed(seed:String) :Result<String,int> {`
- `function ed25519_generate_with_random` — `function ed25519_generate_with_random(random:String) :Result<EdKeyPair,int> {`
- `function ed25519_generate` — `function ed25519_generate():Result<EdKeyPair,int> {`
- `function ed25519_sign` — `function ed25519_sign(seed:String,message:String) :Result<String,int> {`
- `function ed25519_verify` — `function ed25519_verify(public_key:String,message:String, signature:String):Result<bool,int> {`
- `function ed25519_spki_der` — `function ed25519_spki_der(public_key:String) :Result<String,int> {`
- `function ed25519_pkcs8_der` — `function ed25519_pkcs8_der(seed:String):Result<String,int> {`

## Methods

- `identity():EdPoint`
- `base():EdPoint`
- `add(pt:EdPoint,qt:EdPoint):EdPoint`
- `dbl(pt:EdPoint):EdPoint`
- `select_pt(mask:long long, a:EdPoint,b:EdPoint):EdPoint`
- `scalar_mul(k:Vector<long long>, pt:EdPoint):EdPoint`
- `encode(pt:EdPoint):String`
- `is_identity(pt:EdPoint):bool`
- `is_small_order(pt:EdPoint):bool`
- `wipe():void`
