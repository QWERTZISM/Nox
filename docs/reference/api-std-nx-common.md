# `std/nx/common.nx`

Import: `import "std/nx/common.nx";` (or the `std:` form where documented in STDLIB.md/NUI.md/WEB.md).

Declarations: 47 top-level, 12 methods.

- `function pyi_host_text` — `function pyi_host_text(n:int):String {`
- `function pyi_is_digit` — `function pyi_is_digit(b:unsigned char):bool {return b>=48 && b<=57;}`
- `function pyi_is_alpha` — `function pyi_is_alpha(b:unsigned char):bool {`
- `function pyi_is_space` — `function pyi_is_space(b:unsigned char):bool {`
- `function pyi_is_alnum` — `function pyi_is_alnum(b:unsigned char):bool {`
- `function pyi_lower_byte` — `function pyi_lower_byte(b:unsigned char):unsigned char {`
- `function pyi_upper_byte` — `function pyi_upper_byte(b:unsigned char):unsigned char {`
- `function pyi_hex_value` — `function pyi_hex_value(b:unsigned char):long long {`
- `function pyi_utf8_first_invalid` — `function pyi_utf8_first_invalid(data:String):long long {`
- `class PyBuilder` — `class PyBuilder {`
- `function pyi_u64_text` — `function pyi_u64_text(value:unsigned long long):String {`
- `function pyi_i64_text` — `function pyi_i64_text(value:long long):String {`
- `function pyi_hex_text` — `function pyi_hex_text(value:unsigned long long,digits:long long):String {`
- `function pyi_parse_i64` — `function pyi_parse_i64(text:string):Result<long long,int> {`
- `function pyi_parse_u64` — `function pyi_parse_u64(text:string):Result<unsigned long long,int> {`
- `function pyi_double_text` — `function pyi_double_text(dvalue:double):String {`
- `function pyi_expand_exponent` — `function pyi_expand_exponent(text:String,exp:long long):String {`
- `function pyi_parse_double_raw` — `function pyi_parse_double_raw(text:string):double {`
- `function pyi_parse_double` — `function pyi_parse_double(text:string):Result<double,int> {`
- `function pyi_ascii_lower` — `function pyi_ascii_lower(text:string):string {`
- `function pyi_ascii_ieq` — `function pyi_ascii_ieq(a:string,b:string):bool {`
- `function pyi_ascii_upper` — `function pyi_ascii_upper(text:string):string {`
- `function pyi_trim` — `function pyi_trim(text:string):string {`
- `function pyi_str_cmp` — `function pyi_str_cmp(a:string,b:string):long long {`
- `function pyi_starts_with` — `function pyi_starts_with(text:string,prefix:string):bool {`
- `function pyi_ends_with` — `function pyi_ends_with(text:string,suffix:string):bool {`
- `function pyi_find` — `function pyi_find(text:string,needle:string,from:long long):long long {`
- `function pyi_replace_all` — `function pyi_replace_all(text:string,old:string,new_text:string):String {`
- `function pyi_m32` — `function pyi_m32(x:unsigned long long):unsigned long long {`
- `function pyi_add32` — `function pyi_add32(a:unsigned long long,b:unsigned long long):unsigned long long {`
- `function pyi_mul32` — `function pyi_mul32(a:unsigned long long,b:unsigned long long):unsigned long long {`
- `function pyi_rotr32` — `function pyi_rotr32(x:unsigned long long,n:unsigned long long):unsigned long long {`
- `function pyi_rotl32` — `function pyi_rotl32(x:unsigned long long,n:unsigned long long):unsigned long long {`
- `struct PyU64` — `struct PyU64 { hi:unsigned long long; lo:unsigned long long; }`
- `function pyi_u64` — `function pyi_u64(hi:unsigned long long,lo:unsigned long long):PyU64 {`
- `function pyi_add64` — `function pyi_add64(a:PyU64,b:PyU64):PyU64 {`
- `function pyi_xor64` — `function pyi_xor64(a:PyU64,b:PyU64):PyU64 {`
- `function pyi_and64` — `function pyi_and64(a:PyU64,b:PyU64):PyU64 {`
- `function pyi_not64` — `function pyi_not64(a:PyU64):PyU64 {`
- `function pyi_shr64` — `function pyi_shr64(a:PyU64,n:unsigned long long):PyU64 {`
- `function pyi_rotr64` — `function pyi_rotr64(a:PyU64,n:unsigned long long):PyU64 {`
- `function pyi_sort_i64` — `function pyi_sort_i64(v:Vector<long long>):Vector<long long> {`
- `function pyi_sort_double` — `function pyi_sort_double(v:Vector<double>):Vector<double> {`
- `function pyi_sort_string` — `function pyi_sort_string(v:Vector<string>):Vector<string> {`
- `function pyi_contains_byte` — `function pyi_contains_byte(text:string,b:unsigned char):bool {`
- `function pyi_hex_digit_upper` — `function pyi_hex_digit_upper(nib:long long):unsigned char {`
- `function pyi_hex_upper` — `function pyi_hex_upper(value:unsigned long long,digits:long long):String {`

## Methods

- `length():long long`
- `append(text:string):void`
- `append_byte(b:unsigned char):void`
- `append_owned(other:String):void`
- `append_repeat(text:string,count:long long):void`
- `append_i64(value:long long):void`
- `append_u64(value:unsigned long long):void`
- `append_double(value:double):void`
- `append_utf8(cp:long long):void`
- `append_u64_bytes(value:unsigned long long,size:long long,big:bool):void`
- `finish():String`
- `peek():String`
