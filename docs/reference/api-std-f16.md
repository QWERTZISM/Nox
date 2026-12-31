# `std/f16.nx`

Import: `import "std/f16.nx";` (or the `std:` form where documented in STDLIB.md/NUI.md/WEB.md).

Declarations: 35 top-level, 0 methods.

- `function f16i_check` — `function f16i_check(h:unsigned int):void {`
- `function f16i_float_bits` — `function f16i_float_bits(v:float):unsigned int {`
- `function f16i_bits_float` — `function f16i_bits_float(pattern:unsigned int):float {`
- `function f16i_double_bits` — `function f16i_double_bits(v:double):unsigned long long {`
- `function f16i_bits_double` — `function f16i_bits_double(pattern:unsigned long long):double {`
- `function f16i_round_shift` — `function f16i_round_shift(value:unsigned long long, shift:long long):unsigned long long {`
- `function f16_signbit` — `function f16_signbit(h:unsigned int):bool {`
- `function f16_is_zero` — `function f16_is_zero(h:unsigned int):bool {`
- `function f16_is_subnormal` — `function f16_is_subnormal(h:unsigned int):bool {`
- `function f16_is_inf` — `function f16_is_inf(h:unsigned int):bool {`
- `function f16_is_nan` — `function f16_is_nan(h:unsigned int):bool {`
- `function f16_is_finite` — `function f16_is_finite(h:unsigned int):bool {`
- `function f16_classify` — `function f16_classify(h:unsigned int):long long {`
- `function f16_neg` — `function f16_neg(h:unsigned int):unsigned int {`
- `function f16_abs` — `function f16_abs(h:unsigned int):unsigned int {`
- `function f16_to_f32_bits` — `function f16_to_f32_bits(h:unsigned int):unsigned int {`
- `function f16_to_f32` — `function f16_to_f32(h:unsigned int):float {`
- `function f16_to_f64_bits` — `function f16_to_f64_bits(h:unsigned int):unsigned long long {`
- `function f16_to_f64` — `function f16_to_f64(h:unsigned int):double {`
- `function f16i_narrow` — `function f16i_narrow(sign:unsigned int,exp:long long, significand:unsigned long long, frac_bits:long long):unsigned int {`
- `function f32_bits_to_f16` — `function f32_bits_to_f16(pattern:unsigned int):unsigned int {`
- `function f32_to_f16` — `function f32_to_f16(v:float):unsigned int {`
- `function f64_bits_to_f16` — `function f64_bits_to_f16(pattern:unsigned long long):unsigned int {`
- `function f64_to_f16` — `function f64_to_f16(v:double):unsigned int {`
- `function f16_add` — `function f16_add(a:unsigned int,b:unsigned int):unsigned int {`
- `function f16_sub` — `function f16_sub(a:unsigned int,b:unsigned int):unsigned int {`
- `function f16_mul` — `function f16_mul(a:unsigned int,b:unsigned int):unsigned int {`
- `function f16_div` — `function f16_div(a:unsigned int,b:unsigned int):unsigned int {`
- `function f16_eq` — `function f16_eq(a:unsigned int,b:unsigned int):bool {`
- `function f16_ne` — `function f16_ne(a:unsigned int,b:unsigned int):bool {`
- `function f16_lt` — `function f16_lt(a:unsigned int,b:unsigned int):bool {`
- `function f16_le` — `function f16_le(a:unsigned int,b:unsigned int):bool {`
- `function f16_gt` — `function f16_gt(a:unsigned int,b:unsigned int):bool {`
- `function f16_ge` — `function f16_ge(a:unsigned int,b:unsigned int):bool {`
- `function f16_compare` — `function f16_compare(a:unsigned int,b:unsigned int):long long {`
