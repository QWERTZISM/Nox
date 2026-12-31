# Checked arithmetic and panics

Integer +,-,* checked at operand width, panic on overflow; truncating division, dividend-signed remainder; shift wraps as bit pattern with count checked; IEEE float never panics; bounds checked; alloc(0) panics. Explicit `wrapping_add/sub/mul/neg/div/rem/shl/shr` intrinsics wrap modulo 2^width at the operand type (division by zero still panics; shift counts are masked) — see SEMANTICS S3.7. A panic prints reason and source location to stderr and exits 101, with no unwinding or cleanup (S0, [panic](panic.md)). Server isolation is by supervisor worker restart (std/web), not unwinding.

```Nox
print(7/2);
print(-7%2);
print(1<<4);
let a:int=2147483647;
print(wrapping_add(a,1));
```
```output
3
-1
16
-2147483648
```
