# `std/nx/aes_core.nx`

Import: `import "std/nx/aes_core.nx";` (or the `std:` form where documented in STDLIB.md/NUI.md/WEB.md).

Declarations: 19 top-level, 3 methods.

- `function pyi3a_xtime` — `function pyi3a_xtime(x:long long):long long {`
- `function pyi3a_gf_mul` — `function pyi3a_gf_mul(a:long long,b:long long):long long {`
- `function pyi3a_rotl8` — `function pyi3a_rotl8(v:long long,n:long long):long long {`
- `function pyi3a_gf_inv` — `function pyi3a_gf_inv(x:long long):long long {`
- `function pyi3a_sbox_byte` — `function pyi3a_sbox_byte(x:long long):long long {`
- `struct Pyi3aPlanes` — `struct Pyi3aPlanes {`
- `function pyi3a_xor_planes` — `function pyi3a_xor_planes(a:Pyi3aPlanes,b:Pyi3aPlanes):Pyi3aPlanes {`
- `function pyi3a_block_planes` — `function pyi3a_block_planes(data:String,off:long long):Pyi3aPlanes {`
- `function pyi3a_plane_byte` — `function pyi3a_plane_byte(p:Pyi3aPlanes,i:long long):long long {`
- `function pyi3a_append_planes` — `function pyi3a_append_planes(out:String,p:Pyi3aPlanes):String {`
- `function pyi3a_transpose8` — `function pyi3a_transpose8(w:long long):long long {`
- `function pyi3a_chunk_planes` — `function pyi3a_chunk_planes(w:long long):Pyi3aPlanes {`
- `function pyi3a_group_word` — `function pyi3a_group_word(p:Pyi3aPlanes,off:long long):long long {`
- `function pyi3a_word64be` — `function pyi3a_word64be(hi:unsigned long long, lo:unsigned long long):long long {`
- `function pyi3a_inc_counter` — `function pyi3a_inc_counter(block:String,inc32_only:bool):String {`
- `class Pyi3aSched` — `class Pyi3aSched {`
- `function pyi3a_schedule` — `function pyi3a_schedule(key:String):Result<Pyi3aSched,int> {`
- `function pyi3a_xor` — `function pyi3a_xor(a:String,b:String):String {`
- `function pyi3a_ct_equal` — `function pyi3a_ct_equal(a:String,b:String):bool {`

## Methods

- `crypt(state:Pyi3aPlanes, encrypt:bool):Pyi3aPlanes`
- `crypt4(state:Pyi3aPlanes, encrypt:bool):Pyi3aPlanes`
- `ctr(counter:String,data:String, inc32_only:bool):String`
