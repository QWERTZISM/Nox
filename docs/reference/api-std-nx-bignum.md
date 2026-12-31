# `std/nx/bignum.nx`

Import: `import "std/nx/bignum.nx";` (or the `std:` form where documented in STDLIB.md/NUI.md/WEB.md).

Declarations: 39 top-level, 11 methods.

- `function bni_mask` — `function bni_mask():long long {return 67108863;}`
- `function bn_zero` — `function bn_zero():Vector<long long> {`
- `function bn_one` — `function bn_one():Vector<long long> {`
- `function bn_from_long` — `function bn_from_long(x:long long):Vector<long long> {`
- `function bn_trim` — `function bn_trim(v:Vector<long long>):Vector<long long> {`
- `function bn_is_zero` — `function bn_is_zero(a:Vector<long long>):bool {`
- `function bn_is_one` — `function bn_is_one(a:Vector<long long>):bool {`
- `function bn_is_odd` — `function bn_is_odd(a:Vector<long long>):bool {`
- `function bn_cmp` — `function bn_cmp(a:Vector<long long>,b:Vector<long long>):long long {`
- `function bn_eq` — `function bn_eq(a:Vector<long long>,b:Vector<long long>):bool {`
- `function bn_bit_length` — `function bn_bit_length(a:Vector<long long>):long long {`
- `function bn_test_bit` — `function bn_test_bit(a:Vector<long long>,bit:long long):bool {`
- `function bn_add` — `function bn_add(a:Vector<long long>,b:Vector<long long>) :Vector<long long> {`
- `function bn_sub` — `function bn_sub(a:Vector<long long>,b:Vector<long long>) :Vector<long long> {`
- `function bn_add_small` — `function bn_add_small(a:Vector<long long>,x:long long) :Vector<long long> {`
- `function bn_mul_small` — `function bn_mul_small(a:Vector<long long>,x:long long) :Vector<long long> {`
- `function bn_div_small` — `function bn_div_small(a:Vector<long long>,x:long long) :Vector<long long> {`
- `function bn_mod_small` — `function bn_mod_small(a:Vector<long long>,x:long long):long long {`
- `function bn_mul` — `function bn_mul(a:Vector<long long>,b:Vector<long long>) :Vector<long long> {`
- `function bn_shl_bits` — `function bn_shl_bits(a:Vector<long long>,nbits:long long) :Vector<long long> {`
- `function bn_shr_bits` — `function bn_shr_bits(a:Vector<long long>,nbits:long long) :Vector<long long> {`
- `class BnDivMod` — `class BnDivMod {`
- `function bn_divmod` — `function bn_divmod(u:Vector<long long>,v:Vector<long long>) :Result<BnDivMod,int> {`
- `function bn_mod` — `function bn_mod(a:Vector<long long>,m:Vector<long long>) :Result<Vector<long long>,int> {`
- `function bn_gcd` — `function bn_gcd(a:Vector<long long>,b:Vector<long long>) :Vector<long long> {`
- `class BniSigned` — `class BniSigned {`
- `function bni_signed_sub` — `function bni_signed_sub(a:BniSigned,b:BniSigned):BniSigned {`
- `function bni_signed_mul_bn` — `function bni_signed_mul_bn(a:BniSigned,q:Vector<long long>) :BniSigned {`
- `function bn_modinv` — `function bn_modinv(a:Vector<long long>,m:Vector<long long>) :Result<Vector<long long>,int> {`
- `function bn_from_bytes` — `function bn_from_bytes(data:String):Vector<long long> {`
- `function bn_to_bytes` — `function bn_to_bytes(a:Vector<long long>,width:long long) :Result<String,int> {`
- `function bn_to_bytes_min` — `function bn_to_bytes_min(a:Vector<long long>):String {`
- `function bn_from_hex` — `function bn_from_hex(text:string):Result<Vector<long long>,int> {`
- `function bn_to_hex` — `function bn_to_hex(a:Vector<long long>):String {`
- `function bni_pad` — `function bni_pad(a:Vector<long long>,n:long long) :Vector<long long> {`
- `class BnMont` — `class BnMont {`
- `function bn_mont_new` — `function bn_mont_new(modulus:Vector<long long>) :Result<BnMont,int> {`
- `function bn_modpow` — `function bn_modpow(base:Vector<long long>,exp:Vector<long long>, modulus:Vector<long long>):Result<Vector<long long>,int> {`
- `function bn_modpow_fixed` — `function bn_modpow_fixed(base:Vector<long long>, exp:Vector<long long>,modulus:Vector<long long>, nbits:long long):Result<Vector<long long>,int> {`

## Methods

- `mul(a:Vector<long long>, b:Vector<long long>):Vector<long long>`
- `sqr(a:Vector<long long>) :Vector<long long>`
- `to_mont(a:Vector<long long>) :Vector<long long>`
- `from_mont(a:Vector<long long>) :Vector<long long>`
- `add(a:Vector<long long>, b:Vector<long long>):Vector<long long>`
- `sub(a:Vector<long long>, b:Vector<long long>):Vector<long long>`
- `neg(a:Vector<long long>) :Vector<long long>`
- `select(mask:long long, a:Vector<long long>,b:Vector<long long>) :Vector<long long>`
- `pow(a:Vector<long long>, exp:Vector<long long>):Vector<long long>`
- `inv(a:Vector<long long>) :Vector<long long>`
- `pow_fixed(a:Vector<long long>, exp:Vector<long long>,nbits:long long) :Vector<long long>`
