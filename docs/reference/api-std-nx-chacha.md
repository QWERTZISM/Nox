# `std/nx/chacha.nx`

Import: `import "std/nx/chacha.nx";` (or the `std:` form where documented in STDLIB.md/NUI.md/WEB.md).

Declarations: 15 top-level, 0 methods.

- `function pyi3c_m32` — `function pyi3c_m32(x:unsigned long long):unsigned long long {`
- `function pyi3c_add32` — `function pyi3c_add32(a:unsigned long long,b:unsigned long long) :unsigned long long {`
- `function pyi3c_rotl32` — `function pyi3c_rotl32(x:unsigned long long,n:unsigned long long) :unsigned long long {`
- `function pyi3c_load32` — `function pyi3c_load32(data:String,off:long long):unsigned long long {`
- `function pyi3c_store32` — `function pyi3c_store32(value:unsigned long long):String {`
- `struct Pyi3cQuad` — `struct Pyi3cQuad {`
- `function pyi3c_quarter` — `function pyi3c_quarter(a:unsigned long long,b:unsigned long long, c:unsigned long long,d:unsigned long long):Pyi3cQuad {`
- `function pyi3c_block` — `function pyi3c_block(key:String,nonce:String, counter:unsigned long long):String {`
- `function chacha20_crypt` — `function chacha20_crypt(key:String,nonce:String,counter:long long, data:String):Result<String,int> {`
- `function poly1305_mac` — `function poly1305_mac(key:String,message:String):Result<String,int> {`
- `function pyi3c_aead_mac_data` — `function pyi3c_aead_mac_data(aad:String,ciphertext:String):String {`
- `function pyi3c_aead_tag` — `function pyi3c_aead_tag(key:String,nonce:String,aad:String, ciphertext:String):Result<String,int> {`
- `function pyi3c_ct_equal` — `function pyi3c_ct_equal(a:String,b:String):bool {`
- `function chacha20poly1305_encrypt` — `function chacha20poly1305_encrypt(key:String,nonce:String, plaintext:String,aad:String):Result<String,int> {`
- `function chacha20poly1305_decrypt` — `function chacha20poly1305_decrypt(key:String,nonce:String, ciphertext_and_tag:String,aad:String):Result<String,int> {`
