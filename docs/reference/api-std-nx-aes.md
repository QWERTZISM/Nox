# `std/nx/aes.nx`

Import: `import "std/nx/aes.nx";` (or the `std:` form where documented in STDLIB.md/NUI.md/WEB.md).

Declarations: 21 top-level, 5 methods.

- `function aes_encrypt_block` — `function aes_encrypt_block(key:String,data:String):Result<String,int> {`
- `function aes_decrypt_block` — `function aes_decrypt_block(key:String,data:String):Result<String,int> {`
- `function aes_pkcs7_pad_to` — `function aes_pkcs7_pad_to(data:String,block_size:long long) :Result<String,int> {`
- `function aes_pkcs7_pad` — `function aes_pkcs7_pad(data:String):String {`
- `function aes_pkcs7_unpad_from` — `function aes_pkcs7_unpad_from(data:String,block_size:long long) :Result<String,int> {`
- `function aes_pkcs7_unpad` — `function aes_pkcs7_unpad(data:String):Result<String,int> {`
- `function pyi3a_ecb` — `function pyi3a_ecb(key:String,data:String,encrypt:bool) :Result<String,int> {`
- `function aes_ecb_encrypt` — `function aes_ecb_encrypt(key:String,data:String):Result<String,int> {`
- `function aes_ecb_decrypt` — `function aes_ecb_decrypt(key:String,data:String):Result<String,int> {`
- `function aes_cbc_encrypt` — `function aes_cbc_encrypt(key:String,iv:String,data:String) :Result<String,int> {`
- `function aes_cbc_decrypt` — `function aes_cbc_decrypt(key:String,iv:String,data:String) :Result<String,int> {`
- `function aes_ctr_crypt` — `function aes_ctr_crypt(key:String,counter_block:String,data:String) :Result<String,int> {`
- `struct Pyi3aU128` — `struct Pyi3aU128 {`
- `function pyi3a_load128` — `function pyi3a_load128(data:String):Pyi3aU128 {`
- `class Pyi3aGhashKey` — `class Pyi3aGhashKey {`
- `function pyi3a_ghash_key` — `function pyi3a_ghash_key(h:Pyi3aU128):Pyi3aGhashKey {`
- `class Pyi3aGcm` — `class Pyi3aGcm {`
- `function pyi3a_gcm_setup` — `function pyi3a_gcm_setup(key:String,nonce:String) :Result<Pyi3aGcm,int> {`
- `function pyi3a_inc32` — `function pyi3a_inc32(block:String):String {`
- `function aes_gcm_encrypt` — `function aes_gcm_encrypt(key:String,nonce:String,plaintext:String, aad:String):Result<String,int> {`
- `function aes_gcm_decrypt` — `function aes_gcm_decrypt(key:String,nonce:String, ciphertext_and_tag:String,aad:String):Result<String,int> {`

## Methods

- `mul(x:Pyi3aU128):Pyi3aU128`
- `absorb(acc:Pyi3aU128, data:String):Pyi3aU128`
- `hash(aad:String, ciphertext:String):Pyi3aU128`
- `j0(nonce:String):String`
- `tag(aad:String, ciphertext:String):String`
