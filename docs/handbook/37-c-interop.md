# C interop: the remaining C things

## The problem

Systems code eventually needs what C has —
inline assembly, raw pointers, printf-style varargs,
setjmp, signals, goto. ## Why this feature exists

Replacing C
means these cannot be missing, but they also cannot import
C's undefined behaviour wholesale. ## What breaks without it

Without the safety gates: an asm template that jumps out skips cleanup;
a longjmp after return corrupts the stack; a goto across a
declaration double-drops. So each form is unsafe-only or
checked, and invalid use is a compile error, a trap, or an
error code — never silent UB. Full contract: CINTEROP.md.

```Nox
unsafe {
    print(asm_i64("mov $1, $0; add $2, $0", "=r,r,i", "", 40, 2));
    let x:int[4]=[10,20,30,40];
    let p=&x[0];
    let q=ptr_byte_offset(p,4);
    print(*q);
}
let i:int=0;
label retry;
i=i+1;
if i<3 {goto retry;}
print(i);
print(select_type(1, int: 10, default: 30));
```

```output
42
20
3
10
```

Varargs, checkpoint and signals live in
`std/cinterop.nx` (see `examples/cinterop.nx`): stage
arguments and call `c_format("%lld %.1f %s")`, register a
callback for C variadic callers, `checkpoint`/
`checkpoint_jump` instead of setjmp/longjmp, and
`signal_install`/`signal_wait` for async-signal-safe
capture. `nx cheader demo.h` turns a C header into Nox
bindings, reporting anything it skips.

## Exercise

Write a retry loop with `label`/`goto` that
counts to 5, then move a declaration between the label and
the goto and read the compiler's rejection — that rejection
is the cleanup guarantee. Solution: declare before the
label and assign after it.

## Common mistake

Asm outside `unsafe` (rejected: inline
assembly requires unsafe); a template containing `call` or
`jmp` (rejected: control flow would skip cleanup); forward
`goto` (rejected: use `if`/`defer`); `int_to_ptr(0)`
(traps: null pointer); formatting with the wrong kind for
a conversion (caller contract, UB as in C — keep formats
literal and matched).
