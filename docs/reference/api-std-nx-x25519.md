# `std/nx/x25519.nx`

Import: `import "std/nx/x25519.nx";` (or the `std:` form where documented in STDLIB.md/NUI.md/WEB.md).

Declarations: 12 top-level, 1 methods.

- `function x25519_prime` — `function x25519_prime():Vector<long long> {`
- `function x25519_clamp` — `function x25519_clamp(scalar:String):String {`
- `function xi_le_to_bn` — `function xi_le_to_bn(data:String):Vector<long long> {`
- `function xi_bn_to_le` — `function xi_bn_to_le(value:Vector<long long>,width:long long) :String {`
- `function x25519` — `function x25519(private_key:String,peer_public:String) :Result<String,int> {`
- `function x25519_basepoint` — `function x25519_basepoint():String {`
- `function x25519_public_from_private` — `function x25519_public_from_private(private_key:String) :Result<String,int> {`
- `class X25519KeyPair` — `class X25519KeyPair {`
- `function x25519_generate_with_random` — `function x25519_generate_with_random(random:String) :Result<X25519KeyPair,int> {`
- `function x25519_generate` — `function x25519_generate():Result<X25519KeyPair,int> {`
- `function x25519_spki_der` — `function x25519_spki_der(public_key:String):Result<String,int> {`
- `function x25519_pkcs8_der` — `function x25519_pkcs8_der(private_key:String) :Result<String,int> {`

## Methods

- `wipe():void`
