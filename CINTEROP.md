# Remaining C surface (0.101)

Audit-first tranche: what C has that Nox did not, what was
already present, what landed, and what is deliberately
excluded as UB or replaced by a safer design. Normative
rules: SEMANTICS S5.5/S5.6/S7.5. Tests: `tests/cinterop.py`
(in `make test`), example `examples/cinterop.nx`.

## Already present before 0.101 (verified, not re-claimed)

- Unions (numeric fields, overlay at offset 0, cross-field
  read requires `unsafe`), packed structs, `sizeof`/
  `alignof`/`offsetof`, struct-by-value C ABI both ways.
- `bits`/`with_bits` checked bitfield access on unsigned
  storage; volatile/MMIO load/store; atomics
  load/store/fetch_add/fetch_sub/exchange/cmpxchg/fence
  with compile-time-validated memory orders.
- `ptr_offset`/`ptr_diff` (bounds-checked), `addr_of`,
  `string_addr`, whitelist `asm("pause")`/`asm_u32`,
  `extern function` + callbacks, aggregate ABI coercion.
- Generics (superior to `_Generic` for most uses),
  `defer` (superior to goto-cleanup), build tags and
  `comptime` (superior to most preprocessor uses).

## Landed in 0.101

### Arbitrary inline assembly (unsafe-only)
`asm_i64("tmpl","=r,r,i","memory,cc",a,b)`,
`asm_i32`/`asm_f64`/`asm_f32`, statement `asm_void(...)`,
checked 4-lane view statements `asm_v4i32`/`asm_v4f32`,
and x86-gated `_x86` forms of each (emit no asm off
x86-64; value forms yield zero) with safe
`target_is_x86_64()`. Template is target assembly with
LLVM `$0..$n` placeholders (`%%`/`$$` literal forms);
constraints are typed: `r` integer, `i` literal immediate,
`x` FP or 128-bit vector view, `m`/`=m`/`+m`
bounds-checked memory operand (no displacement/index
forms), `{reg}` by class (`{ymm}`/`{zmm}` rejected);
outputs `=r`/`+r`/`=x`/`+x`/`={reg}`/`+{reg}` plus
early-clobber `=&r`/`=&x` (tied forms' first input is
operand $1); clobbers are validated names emitted as
`~{name}`; at most 8 inputs. `asm_void` and any `memory`
clobber imply `sideeffect`. Validation rejects quotes,
backslashes, templates over 512 bytes, and control-flow
mnemonics (`call`/`ret`/`jmp`/`jcc`/`b`/`bl`/`jal`/...) so
asm cannot break the CFG or skip cleanup — use linked glue
for that. Forbidden in `unsafe scoped`, like whitelist asm.
Multi-arch: same syntax on x86_64/aarch64/riscv64/armv7
(template text is the target's; IR-gated in tests, executed
on x86_64).

### Raw pointer arithmetic + pointer/integer casts
`ptr_to_int(p)`, `ptr_is_null(p)` (unsafe-only expressions);
`let q=ptr_byte_offset(p,n);` byte-granular checked
arithmetic (destination must stay inside the allocation
and on an element boundary; both trap);
`let p:int*=int_to_ptr(addr);` traps on null or misaligned
addresses. `int_to_ptr` results carry no bounds metadata,
so `ptr_offset`/`ptr_byte_offset` on them reject at
compile time; dereferencing any other address is the
caller's provenance responsibility (S5.2), exactly as with
FFI pointers. There is no unchecked offset: checked is the
only option, by design.

### goto/labels (backward-only, cleanup-checked)
`label name;` ... `goto name;` for retry loops. A goto is
accepted only when the binding table is identical to the
label's (no declaration, defer, move or drop in between),
the label scope encloses the goto, and loop depth does not
decrease. Forward goto, goto into a block, and goto across
declarations are compile-time rejects; forward flow uses
`if`/`while`, cleanup paths use `defer`/Result.

### select_type (_Generic-like)
`select_type(x, int: a, double: b, default: c)` evaluates
`x` once and only the arm matching its static type;
non-selected arms are not type-checked or evaluated
(C `_Generic` semantics). `default` must be last.

### Atomics/volatile depth
Atomics now cover 8/16/32/64-bit integer pointers and
`atomic_fetch_and/or/xor` in addition to the existing set;
memory-order validation unchanged. Volatile already
covered all integer widths (verified).

### C varargs, both directions (`std/cinterop.nx`)
Nox -> C: stage up to 4 arguments
(`c_varargs_int/double/string`), then `c_format(fmt)` /
`c_printf(fmt)` make a real C variadic call (generated
dispatch per kind pattern; >4 arguments is `-E2BIG`, no
libffi dependency). A format/argument mismatch is UB
exactly as in C: the format must be a trusted literal.
C -> Nox: `nx2_c_variadic(fmt, ...)` is a real C variadic
function in the seam; it parses conversions
(`%d/%u/%x/%c/%ld/%lld/%f/%s/%p`, width/precision/flags,
`*` width/precision consumed), extracts up to 16 values,
and invokes the registered `CVarCallback`; getters are
valid only during the callback. `%n` and unknown
conversions return `-EINVAL` before any callback.
Variadic `extern function` declarations remain rejected;
this module is the supported path.

### Checkpoint (setjmp/longjmp equivalent)
`checkpoint(body)` runs `body(0)`; `checkpoint_jump(code)`
(non-zero) unwinds to the innermost active checkpoint of
the same owner (async task inside a fiber, OS thread
outside one), which returns `code`; nesting to depth 8.
Jumping with no active checkpoint, code 0, from another
fiber or thread, or after the fiber migrated to another
worker thread returns `-EINVAL` instead of C's UB
(item 28-F). Cleanup
(defer/destructors) inside the body does **not** run on a
jump — the setjmp contract, stated plainly; prefer
Result/goto. Item-29 checker gate: a direct
`checkpoint_jump`, or a call to a function that may jump
(direct-call propagation), while cleanup is live in the
calling frame is rejected at compile time unless the
call is inside an explicit `unsafe` block (the
acknowledgement that cleanup will be skipped) or the
resources are dropped first; literal code 0 and
`defer`ring a jumping call are also rejected.
`checkpoint()` itself is unrestricted — the jump lands
inside it and caller cleanup still runs. Indirect paths
(callbacks, methods, generic instantiations, closures,
extern C) are not propagated: jumping through them over
live cleanup or held locks remains the caller's contract. There is no `sigsetjmp` mask saving: signal
mask is unchanged across a jump (documented divergence).

### Signal handling depth (POSIX)
`signal_install(sig, mode)` mode 0 capture / 1 ignore /
2 default; capture is async-signal-safe (atomic counter +
self-pipe byte, no Nox code in handler context);
`signal_wait(ms)`, `signal_count/take`, `signal_raise`,
`signal_block/unblock/masked` (pthread_sigmask).
SIGKILL/SIGSTOP capture/ignore/block return `-EINVAL`.
Windows returns `-ENOSYS` (labelled, not faked).

### Bitfields
C bitfield *declarations* remain a deliberate exclusion
(C layout is implementation-defined). Checked equivalent:
`bits`/`with_bits` plus `std/bit.nx`
`bitfield_get/set/get_signed/set_signed` (range and value
validated, panic on violation, never silent truncation).

### Preprocessor interop
No preprocessor in the language (build tags + `comptime` +
`const` replace it). Interop path: `nx cheader [-D NAME]
header.h` translates a C header subset to Nox bindings —
numeric/string `#define`s, typedef struct/union/enum with
scalar fields, prototypes as `extern function` — honouring
`#ifdef/#ifndef/#else/#endif`. Variadic prototypes,
bitfields, function pointers and non-FFI-safe types are
reported as skipped with a reason, never mistranslated;
`#include` is reported, not followed.

## Deliberate exclusions (UB in C, not reproduced)

- Pointer comparison/ordering, null literal, unchecked
  pointer arithmetic, pointer provenance laundering.
- Forward goto, goto across cleanup, Duff's device,
  computed goto / labels-as-values.
- `setjmp` from another thread / after return, `longjmp`
  with code 0, jumping over VLA/alloc cleanup.
- Variadic extern declarations, `%n`, format-string
  trust (caller contract, as in C).
- C bitfield declarations, `_Generic` with side-effecting
  controlling expression evaluation differences,
  preprocessor token pasting/stringification in-source.
- `volatile` as synchronization (still not a fence;
  use atomics/asm barriers), signal handlers running
  arbitrary code.

## Limits, labelled

Frontend-only language forms (seed rejects, S9). Asm
inputs i64/i32 only, ≤4, no memory operands (`m`), no
floating/SIMD constraints. Varargs Nox->C ≤4 arguments,
output ≤8191 bytes. Signals POSIX-only. Checkpoint depth
≤8, no mask saving. Not stable/1.0.
