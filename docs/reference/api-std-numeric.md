# `std/numeric.nx`

Import: `import "std/numeric.nx";` (or the `std:` form where documented in STDLIB.md/NUI.md/WEB.md).

Declarations: 17 top-level, 2 methods.

- `function gcd` — `function gcd(a:unsigned long long,b:unsigned long long):unsigned long long {`
- `function int_power` — `function int_power(base:long long,exponent:unsigned int):long long {`
- `function integer_sqrt` — `function integer_sqrt(n:unsigned long long):unsigned long long {`
- `function numeric_splitmix64` — `function numeric_splitmix64(state:unsigned long long):unsigned long long {`
- `function numeric_rotl64` — `function numeric_rotl64(x:unsigned long long,k:unsigned long long):unsigned long long {`
- `class Xoshiro256` — `class Xoshiro256 {`
- `function monte_carlo_pi_count` — `function monte_carlo_pi_count(n:long long,seed:unsigned long long):long long {`
- `function i32vec_filled` — `function i32vec_filled(n:long long,value:int):Vector<int> {`
- `function i32vec_range` — `function i32vec_range(n:long long):Vector<int> {`
- `function i32vec_sum_checked` — `function i32vec_sum_checked(v:Vector<int>):int {`
- `function i32vec_sum_i64` — `function i32vec_sum_i64(v:Vector<int>):long long {`
- `function i32vec_dot_i64` — `function i32vec_dot_i64(a:Vector<int>,b:Vector<int>) :Result<long long,int> {`
- `function i32vec_min` — `function i32vec_min(v:Vector<int>):Result<int,int> {`
- `function i32vec_max` — `function i32vec_max(v:Vector<int>):Result<int,int> {`
- `function i32vec_to_i64` — `function i32vec_to_i64(v:Vector<int>):Vector<long long> {`
- `function i32vec_from_i64` — `function i32vec_from_i64(v:Vector<long long>) :Result<Vector<int>,int> {`
- `function i32vec_add_scalar_checked` — `function i32vec_add_scalar_checked(v:Vector<int>,delta:int) :Vector<int> {`

## Methods

- `next_u64():unsigned long long`
- `next_double():double`
