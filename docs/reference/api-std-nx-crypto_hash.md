# `std/nx/crypto_hash.nx`

Import: `import "std/nx/crypto_hash.nx";` (or the `std:` form where documented in STDLIB.md/NUI.md/WEB.md).

Declarations: 28 top-level, 0 methods.

- `function chi_m32` — `function chi_m32(x:unsigned long long):unsigned long long {`
- `function chi_rotr32` — `function chi_rotr32(x:unsigned long long,n:unsigned long long) :unsigned long long {`
- `function chi_shr32` — `function chi_shr32(x:unsigned long long,n:unsigned long long) :unsigned long long {`
- `function chi_k256` — `function chi_k256(i:long long):unsigned long long {`
- `function chi_h256` — `function chi_h256(i:long long):unsigned long long {`
- `struct Chi64` — `struct Chi64 { hi:unsigned long long; lo:unsigned long long; }`
- `function chi64` — `function chi64(hi:unsigned long long,lo:unsigned long long) :Chi64 {return Chi64(hi,lo);}`
- `function chi64_add` — `function chi64_add(a:Chi64,b:Chi64):Chi64 {`
- `function chi64_xor` — `function chi64_xor(a:Chi64,b:Chi64):Chi64 {`
- `function chi64_and` — `function chi64_and(a:Chi64,b:Chi64):Chi64 {`
- `function chi64_not` — `function chi64_not(a:Chi64):Chi64 {`
- `function chi64_rotr` — `function chi64_rotr(a:Chi64,n:unsigned long long):Chi64 {`
- `function chi64_shr` — `function chi64_shr(a:Chi64,n:unsigned long long):Chi64 {`
- `function chi_k512` — `function chi_k512(i:long long):Chi64 {`
- `function chi_h512` — `function chi_h512(i:long long):Chi64 {`
- `function chi_h384` — `function chi_h384(i:long long):Chi64 {`
- `function chi_store32` — `function chi_store32(v:unsigned long long):String {`
- `function crypto_sha256` — `function crypto_sha256(data:String):String {`
- `function chi_sha512_core` — `function chi_sha512_core(data:String,use384:bool):String {`
- `function crypto_sha512` — `function crypto_sha512(data:String):String {`
- `function crypto_sha384` — `function crypto_sha384(data:String):String {`
- `function crypto_sha1` — `function crypto_sha1(data:String):String {`
- `function crypto_hash_len` — `function crypto_hash_len(name:string):long long {`
- `function crypto_hash_block_len` — `function crypto_hash_block_len(name:string):long long {`
- `function crypto_hash` — `function crypto_hash(name:string,data:String) :Result<String,int> {`
- `function crypto_hmac` — `function crypto_hmac(name:string,key:String,message:String) :Result<String,int> {`
- `function crypto_hex` — `function crypto_hex(data:String):String {`
- `function crypto_unhex` — `function crypto_unhex(text:string):Result<String,int> {`
