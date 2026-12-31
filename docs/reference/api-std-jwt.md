# `std/jwt.nx`

Import: `import "std/jwt.nx";` (or the `std:` form where documented in STDLIB.md/NUI.md/WEB.md).

Declarations: 40 top-level, 1 methods.

- `function jwti_b64url_encode` — `function jwti_b64url_encode(data:String):String {`
- `function jwti_b64url_decode` — `function jwti_b64url_decode(text:string) :Result<String,int> {`
- `function jwti_compact_json` — `function jwti_compact_json(value:PyJsonValue):String {`
- `function jwt_sign_hs256` — `function jwt_sign_hs256(claims:PyJsonValue,key:String) :Result<String,int> {`
- `function jwti_split_token` — `function jwti_split_token(token:string) :Result<Vector<string>,int> {`
- `function jwt_header` — `function jwt_header(token:string) :Result<PyJsonValue,int> {`
- `function jwt_decode_unverified` — `function jwt_decode_unverified(token:string) :Result<PyJsonValue,int> {`
- `function jwti_claim_int` — `function jwti_claim_int(claims:PyJsonValue,name:string) :Option<long long> {`
- `function jwt_verify_hs256` — `function jwt_verify_hs256(token:string,key:String) :Result<PyJsonValue,int> {`
- `function jwt_verify_hs256_at` — `function jwt_verify_hs256_at(token:string,key:String, now:long long,leeway:long long) :Result<PyJsonValue,int> {`
- `function jwti_salsa_words` — `function jwti_salsa_words(block:String) :Vector<unsigned long long> {`
- `class Salsa208` — `class Salsa208 {`
- `function jwti_salsa208` — `function jwti_salsa208(block:String):String {`
- `function jwti_block_mix` — `function jwti_block_mix(block:String,r:long long):String {`
- `function jwti_romix` — `function jwti_romix(block:String,n:long long, r:long long):String {`
- `function scrypt` — `function scrypt(password:String,salt:String,n:long long, r:long long,p:long long,dklen:long long) :Result<String,int> {`
- `function scrypt_hash_encoded` — `function scrypt_hash_encoded(password:String,n:long long, r:long long,p:long long,dklen:long long) :Result<String,int> {`
- `function scrypt_hash_encoded_with_salt` — `function scrypt_hash_encoded_with_salt(password:String, salt:String,n:long long,r:long long,p:long long, dklen:long long):Result<String,int> {`
- `function scrypt_verify_encoded` — `function scrypt_verify_encoded(password:String, encoded:string):Result<bool,int> {`
- `function argon2_available` — `function argon2_available():bool {`
- `function jwti_argon2_params_ok` — `function jwti_argon2_params_ok(password:String, salt:String,t_cost:long long,m_kib:long long, lanes:long long,dklen:long long):bool {`
- `function jwti_argon2_hash` — `function jwti_argon2_hash(password:String,salt:String, t_cost:long long,m_kib:long long,lanes:long long, dklen:long long,encoded:long long) :Result<String,int> {`
- `function argon2_hash` — `function argon2_hash(password:String,salt:String) :Result<String,int> {`
- `function argon2_hash_params` — `function argon2_hash_params(password:String,salt:String, t_cost:long long,m_kib:long long,lanes:long long, dklen:long long):Result<String,int> {`
- `function argon2_hash_encoded` — `function argon2_hash_encoded(password:String) :Result<String,int> {`
- `function argon2_hash_encoded_with_salt` — `function argon2_hash_encoded_with_salt(password:String, salt:String):Result<String,int> {`
- `function argon2_hash_encoded_params` — `function argon2_hash_encoded_params(password:String, salt:String,t_cost:long long,m_kib:long long, lanes:long long,dklen:long long) :Result<String,int> {`
- `function argon2_verify_encoded` — `function argon2_verify_encoded(password:String, encoded:string):Result<bool,int> {`
- `class HpkeSealed` — `class HpkeSealed {`
- `function jwti_i2osp` — `function jwti_i2osp(value:long long,length:long long) :String {`
- `function jwti_hpke_suite_id` — `function jwti_hpke_suite_id():String {`
- `function jwti_kem_suite_id` — `function jwti_kem_suite_id():String {`
- `function jwti_labeled_extract` — `function jwti_labeled_extract(salt:String,label:string, ikm:String,suite_id:String):String {`
- `function jwti_labeled_expand` — `function jwti_labeled_expand(prk:String,label:string, info:String,length:long long,suite_id:String) :Result<String,int> {`
- `function jwti_hpke_shared` — `function jwti_hpke_shared(dh:String,enc:String, recipient_public:String):Result<String,int> {`
- `class HpkeContext` — `class HpkeContext {`
- `function jwti_hpke_key_schedule` — `function jwti_hpke_key_schedule(shared:String,info:String) :Result<HpkeContext,int> {`
- `function hpke_seal_with_ephemeral` — `function hpke_seal_with_ephemeral( recipient_public:String,ephemeral_private:String, info:String,aad:String,plaintext:String) :Result<HpkeSealed,int> {`
- `function hpke_seal` — `function hpke_seal(recipient_public:String,info:String, aad:String,plaintext:String) :Result<HpkeSealed,int> {`
- `function hpke_open` — `function hpke_open(recipient_private:String,enc:String, info:String,aad:String,ciphertext:String) :Result<String,int> {`

## Methods

- `run(original:String):String`
