# `std/nx/fractions.nx`

Import: `import "std/nx/fractions.nx";` (or the `std:` form where documented in STDLIB.md/NUI.md/WEB.md).

Declarations: 45 top-level, 0 methods.

- `struct PyFraction` — `struct PyFraction { numerator:long long; denominator:long long; }`
- `function pyi_frac_mag` — `function pyi_frac_mag(value:long long):unsigned long long {`
- `function pyi_frac_gcd` — `function pyi_frac_gcd(a:unsigned long long,b:unsigned long long):unsigned long long {`
- `function pyi_frac_make` — `function pyi_frac_make(negative:bool,num:unsigned long long,den:unsigned long long):Result<PyFraction,int> {`
- `function fractions_fraction` — `function fractions_fraction(numerator:long long,denominator:long long):Result<PyFraction,int> {`
- `function fractions_from_int` — `function fractions_from_int(value:long long):PyFraction {`
- `function fractions_zero` — `function fractions_zero():PyFraction {return PyFraction(0,1);}`
- `function fractions_one` — `function fractions_one():PyFraction {return PyFraction(1,1);}`
- `function fractions_numerator` — `function fractions_numerator(f:PyFraction):long long {return f.numerator;}`
- `function fractions_denominator` — `function fractions_denominator(f:PyFraction):long long {return f.denominator;}`
- `function fractions_is_integer` — `function fractions_is_integer(f:PyFraction):bool {return f.denominator==1;}`
- `function fractions_is_zero` — `function fractions_is_zero(f:PyFraction):bool {return f.numerator==0;}`
- `function fractions_sign` — `function fractions_sign(f:PyFraction):long long {`
- `function fractions_to_string` — `function fractions_to_string(f:PyFraction):String {`
- `function fractions_repr` — `function fractions_repr(f:PyFraction):String {`
- `function fractions_to_double` — `function fractions_to_double(f:PyFraction):double {`
- `function fractions_neg` — `function fractions_neg(f:PyFraction):Result<PyFraction,int> {`
- `function fractions_abs` — `function fractions_abs(f:PyFraction):Result<PyFraction,int> {`
- `function fractions_reciprocal` — `function fractions_reciprocal(f:PyFraction):Result<PyFraction,int> {`
- `function pyi_frac_mul_mag` — `function pyi_frac_mul_mag(a:unsigned long long,b:unsigned long long):Result<unsigned long long,int> {`
- `function fractions_mul` — `function fractions_mul(a:PyFraction,b:PyFraction):Result<PyFraction,int> {`
- `function fractions_div` — `function fractions_div(a:PyFraction,b:PyFraction):Result<PyFraction,int> {`
- `function pyi_frac_addsub` — `function pyi_frac_addsub(a:PyFraction,b:PyFraction,subtract:bool):Result<PyFraction,int> {`
- `function fractions_add` — `function fractions_add(a:PyFraction,b:PyFraction):Result<PyFraction,int> {`
- `function fractions_sub` — `function fractions_sub(a:PyFraction,b:PyFraction):Result<PyFraction,int> {`
- `function fractions_add_int` — `function fractions_add_int(a:PyFraction,b:long long):Result<PyFraction,int> {`
- `function fractions_mul_int` — `function fractions_mul_int(a:PyFraction,b:long long):Result<PyFraction,int> {`
- `function fractions_pow` — `function fractions_pow(a:PyFraction,exp:long long):Result<PyFraction,int> {`
- `function pyi_frac_cmp_mag` — `function pyi_frac_cmp_mag(an:unsigned long long,ad:unsigned long long,bn:unsigned long long,bd:unsigned long long):long long {`
- `function fractions_compare` — `function fractions_compare(a:PyFraction,b:PyFraction):long long {`
- `function fractions_eq` — `function fractions_eq(a:PyFraction,b:PyFraction):bool {`
- `function fractions_ne` — `function fractions_ne(a:PyFraction,b:PyFraction):bool {`
- `function fractions_lt` — `function fractions_lt(a:PyFraction,b:PyFraction):bool {`
- `function fractions_le` — `function fractions_le(a:PyFraction,b:PyFraction):bool {`
- `function fractions_gt` — `function fractions_gt(a:PyFraction,b:PyFraction):bool {`
- `function fractions_ge` — `function fractions_ge(a:PyFraction,b:PyFraction):bool {`
- `function fractions_compare_int` — `function fractions_compare_int(a:PyFraction,b:long long):long long {`
- `function fractions_floor` — `function fractions_floor(f:PyFraction):long long {`
- `function fractions_ceil` — `function fractions_ceil(f:PyFraction):long long {`
- `function fractions_trunc` — `function fractions_trunc(f:PyFraction):long long {`
- `function fractions_round` — `function fractions_round(f:PyFraction):long long {`
- `function fractions_limit_denominator` — `function fractions_limit_denominator(f:PyFraction,max_denominator:long long):Result<PyFraction,int> {`
- `function fractions_from_double` — `function fractions_from_double(value:double):Result<PyFraction,int> {`
- `function fractions_approximate_double` — `function fractions_approximate_double(value:double,max_denominator:long long):Result<PyFraction,int> {`
- `function fractions_from_string` — `function fractions_from_string(text:string):Result<PyFraction,int> {`
