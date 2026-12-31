# `std/nx/ecdsa.nx`

Import: `import "std/nx/ecdsa.nx";` (or the `std:` form where documented in STDLIB.md/NUI.md/WEB.md).

Declarations: 30 top-level, 7 methods.

- `class EcCurve` — `class EcCurve {`
- `function eci_bn_hex` — `function eci_bn_hex(text:string):Vector<long long> {`
- `function ecdsa_curve` — `function ecdsa_curve(name:string):Result<EcCurve,int> {`
- `function ecdsa_curve_oid` — `function ecdsa_curve_oid(name:string):string {`
- `class EcPoint` — `class EcPoint {`
- `class EcAffine` — `class EcAffine {`
- `class EcContext` — `class EcContext {`
- `function ecdsa_context` — `function ecdsa_context(name:string):Result<EcContext,int> {`
- `function eci_point_bytes` — `function eci_point_bytes(ctx:EcContext,aff:EcAffine) :Result<String,int> {`
- `function ecdsa_public_from_private` — `function ecdsa_public_from_private(name:string, private_key:String):Result<String,int> {`
- `function ecdsa_decode_point` — `function ecdsa_decode_point(name:string,point:String) :Result<EcAffine,int> {`
- `class EcKeyPair` — `class EcKeyPair {`
- `function ecdsa_generate_with_random` — `function ecdsa_generate_with_random(name:string, random:String):Result<EcKeyPair,int> {`
- `function ecdsa_generate` — `function ecdsa_generate(name:string):Result<EcKeyPair,int> {`
- `function eci_rfc6979_k` — `function eci_rfc6979_k(ctx:EcContext,private_key:String, hash_name:string,digest:String) :Result<Vector<long long>,int> {`
- `class EcSignature` — `class EcSignature {`
- `function ecdsa_sign_digest` — `function ecdsa_sign_digest(name:string,private_key:String, hash_name:string,digest:String) :Result<EcSignature,int> {`
- `function ecdsa_sign` — `function ecdsa_sign(name:string,private_key:String, hash_name:string,message:String) :Result<EcSignature,int> {`
- `function ecdsa_signature_der` — `function ecdsa_signature_der(sig:EcSignature):String {`
- `function ecdsa_signature_parse_der` — `function ecdsa_signature_parse_der(der:String) :Result<EcSignature,int> {`
- `function ecdsa_verify_digest` — `function ecdsa_verify_digest(name:string,public_key:String, hash_name:string,digest:String,sig:EcSignature) :Result<bool,int> {`
- `function ecdsa_verify` — `function ecdsa_verify(name:string,public_key:String, hash_name:string,message:String,der_sig:String) :Result<bool,int> {`
- `function ecdsa_sign_der` — `function ecdsa_sign_der(name:string,private_key:String, hash_name:string,message:String) :Result<String,int> {`
- `function ecdsa_spki_der` — `function ecdsa_spki_der(name:string,public_key:String) :Result<String,int> {`
- `function ecdsa_pkcs8_der` — `function ecdsa_pkcs8_der(name:string,private_key:String, public_key:String):Result<String,int> {`
- `class EcParsedKey` — `class EcParsedKey {`
- `function eci_curve_name_from_oid` — `function eci_curve_name_from_oid(oid:String):String {`
- `function eci_parse_alg_ec` — `function eci_parse_alg_ec(alg_der:String) :Result<String,int> {`
- `function ecdsa_parse_spki` — `function ecdsa_parse_spki(der:String):Result<EcParsedKey,int> {`
- `function ecdsa_parse_pkcs8` — `function ecdsa_parse_pkcs8(der:String) :Result<EcParsedKey,int> {`

## Methods

- `dbl(pt:EcPoint):EcPoint`
- `madd(pt:EcPoint, qx:Vector<long long>,qy:Vector<long long>) :EcPoint`
- `select_pt(mask:long long, a:EcPoint,b:EcPoint):EcPoint`
- `scalar_mul(k:Vector<long long>, qx:Vector<long long>,qy:Vector<long long>) :EcPoint`
- `to_affine(pt:EcPoint):EcAffine`
- `is_on_curve(x:Vector<long long>, y:Vector<long long>):bool`
- `wipe():void`
