# `std/nx/rsa.nx`

Import: `import "std/nx/rsa.nx";` (or the `std:` form where documented in STDLIB.md/NUI.md/WEB.md).

Declarations: 41 top-level, 6 methods.

- `class RsaPublicKey` — `class RsaPublicKey {`
- `class RsaPrivateKey` — `class RsaPrivateKey {`
- `function rsai_validate_public` — `function rsai_validate_public(n:Vector<long long>, e:Vector<long long>):long long {`
- `function rsa_public_from_components` — `function rsa_public_from_components(n:Vector<long long>, e:Vector<long long>):Result<RsaPublicKey,int> {`
- `function rsa_mgf1` — `function rsa_mgf1(hash_name:string,seed:String, length:long long):Result<String,int> {`
- `function rsai_digest_info_prefix` — `function rsai_digest_info_prefix(hash_name:string):String {`
- `function rsai_public_op` — `function rsai_public_op(key:RsaPublicKey,input:String) :Result<String,int> {`
- `function rsai_private_op` — `function rsai_private_op(key:RsaPrivateKey,input:String, blind_random:String):Result<String,int> {`
- `function rsai_blind_bytes` — `function rsai_blind_bytes(size:long long) :Result<String,int> {`
- `function rsai_emsa_pkcs1` — `function rsai_emsa_pkcs1(hash_name:string,digest:String, size:long long):Result<String,int> {`
- `function rsa_sign_pkcs1_with_random` — `function rsa_sign_pkcs1_with_random(key:RsaPrivateKey, hash_name:string,message:String,blind_random:String) :Result<String,int> {`
- `function rsa_sign_pkcs1` — `function rsa_sign_pkcs1(key:RsaPrivateKey,hash_name:string, message:String):Result<String,int> {`
- `function rsa_verify_pkcs1` — `function rsa_verify_pkcs1(key:RsaPublicKey,hash_name:string, message:String,signature:String):Result<bool,int> {`
- `function rsai_emsa_pss_encode` — `function rsai_emsa_pss_encode(hash_name:string,digest:String, size:long long,salt:String):Result<String,int> {`
- `function rsa_sign_pss_with_random` — `function rsa_sign_pss_with_random(key:RsaPrivateKey, hash_name:string,message:String,salt:String, blind_random:String):Result<String,int> {`
- `function rsa_sign_pss` — `function rsa_sign_pss(key:RsaPrivateKey,hash_name:string, message:String):Result<String,int> {`
- `function rsa_verify_pss` — `function rsa_verify_pss(key:RsaPublicKey,hash_name:string, message:String,signature:String,salt_len:long long) :Result<bool,int> {`
- `function rsai_oaep_encode` — `function rsai_oaep_encode(hash_name:string,label:String, message:String,size:long long,seed:String) :Result<String,int> {`
- `function rsa_encrypt_oaep_with_random` — `function rsa_encrypt_oaep_with_random(key:RsaPublicKey, hash_name:string,label:String,message:String, seed:String):Result<String,int> {`
- `function rsa_encrypt_oaep` — `function rsa_encrypt_oaep(key:RsaPublicKey,hash_name:string, label:String,message:String):Result<String,int> {`
- `function rsa_decrypt_oaep_with_random` — `function rsa_decrypt_oaep_with_random(key:RsaPrivateKey, hash_name:string,label:String,ciphertext:String, blind_random:String):Result<String,int> {`
- `function rsa_decrypt_oaep` — `function rsa_decrypt_oaep(key:RsaPrivateKey,hash_name:string, label:String,ciphertext:String):Result<String,int> {`
- `class RsaiRng` — `class RsaiRng {`
- `function rsai_small_prime` — `function rsai_small_prime(i:long long):long long {`
- `function rsai_is_probable_prime` — `function rsai_is_probable_prime(candidate:Vector<long long>, rounds:long long):bool {`
- `class RsaiKeyGen` — `class RsaiKeyGen {`
- `function rsai_key_from_primes` — `function rsai_key_from_primes(p:Vector<long long>, q:Vector<long long>,nbits:long long) :Result<RsaPrivateKey,int> {`
- `function rsa_generate_with_seed` — `function rsa_generate_with_seed(nbits:long long,seed:String) :Result<RsaPrivateKey,int> {`
- `function rsa_generate` — `function rsa_generate(nbits:long long) :Result<RsaPrivateKey,int> {`
- `function rsa_private_from_primes` — `function rsa_private_from_primes(p:Vector<long long>, q:Vector<long long>,e:Vector<long long>) :Result<RsaPrivateKey,int> {`
- `function rsa_public_der` — `function rsa_public_der(key:RsaPublicKey):String {`
- `function rsa_spki_der` — `function rsa_spki_der(key:RsaPublicKey):Result<String,int> {`
- `function rsa_private_der` — `function rsa_private_der(key:RsaPrivateKey):String {`
- `function rsa_pkcs8_der` — `function rsa_pkcs8_der(key:RsaPrivateKey):Result<String,int> {`
- `function rsai_parse_ints` — `function rsai_parse_ints(der:String,count:long long) :Result<Vector<Vector<long long>>,int> {`
- `function rsa_parse_public_der` — `function rsa_parse_public_der(der:String) :Result<RsaPublicKey,int> {`
- `function rsa_parse_spki_der` — `function rsa_parse_spki_der(der:String) :Result<RsaPublicKey,int> {`
- `function rsa_parse_private_der` — `function rsa_parse_private_der(der:String) :Result<RsaPrivateKey,int> {`
- `function rsa_parse_pkcs8_der` — `function rsa_parse_pkcs8_der(der:String) :Result<RsaPrivateKey,int> {`
- `function rsa_parse_public_pem` — `function rsa_parse_public_pem(pem:String) :Result<RsaPublicKey,int> {`
- `function rsa_parse_private_pem` — `function rsa_parse_private_pem(pem:String) :Result<RsaPrivateKey,int> {`

## Methods

- `modulus_bytes():String`
- `wipe():void`
- `public_key():RsaPublicKey`
- `next_bytes(count:long long) :Result<String,int>`
- `generate_prime(nbits:long long) :Result<Vector<long long>,int>`
- `generate_key(nbits:long long) :Result<RsaPrivateKey,int>`
