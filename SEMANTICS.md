# Nox normative semantics (0.122.0)

Title tracks the current tree (Phase 1 version sweep, 27 Dec
2026); the clauses below were originally probed on the 0.49
compilers and are asserted by `tests/semantics.py` on the
current tree. Historical version mentions inside clauses are
labelled with the version that introduced the rule.

This document is the normative specification required by P1 item 1 of the
0.39 handoff. It was written by probing the 0.49 compilers (frontend
`nxc-self` and C seed `nixc`) on x86-64 Linux, not from intention. Every
rule below is asserted by `tests/semantics.py`, which runs in `make test`;
spec and behavior therefore cannot drift silently — a behavior change
must change this file and the test together.

Conventions: **S<n>.<m>** numbers rules. "Panic" (historically
"trap") is defined in S0.1.
"Reject" means a compile-time diagnostic with file/line/column and a
nonzero compiler exit; no code is produced. Rules marked **[seed subset]**
describe where the C seed implements less than the frontend; the seed is a
bootstrap subset, not a second language, and every such divergence is
enumerated in S9. Rules marked **[decision]** were genuine design choices
found ambiguous or accidental during the P1 audit; the chosen rule is
implemented and tested, and the owner may reverse it by changing this
file, the test, and the implementation together. Target-dependent rules
are collected in S8; everything else is target-independent as specified,
and since 0.52 all four targets are executed under qemu (S8.1).

## S0. Traps and errors

- **S0.1** A panic (0.80; before 0.80 a bare `llvm.trap`/SIGILL)
  prints to stderr, in this stable format,

      panic: <reason>[: <message>]
        at <file>:<line>:<col> in <function>
        task: <id> [(<name>)]            (only inside a fiber task)
      stack backtrace:                   (unless NIX_BACKTRACE=0)
        0: <function> (+0x<offset>)
        ...

  then exits with code **101** (hosted). Reasons include
  `arithmetic overflow`, `division by zero`, `division overflow`,
  `shift count out of range`, `cast out of range`,
  `index out of bounds`, `slice bounds out of range`,
  `allocation failure`, `assertion failed`, `explicit panic`, and
  `unreachable code reached`. The location is the enclosing
  statement (exact for `panic`/`assert`/`unreachable` statements;
  operator columns inside a statement are not distinguished).
  There is **no unwinding**: no destructor/defer execution and no
  libc `atexit` handlers run; stdio is flushed (`fflush(NULL)`)
  before `_Exit(101)`. Panics are identical at `-O0` and `-O2`
  except that backtrace frames may be inlined away at `-O2`.
  `NIX_BACKTRACE=0` disables the backtrace, `=full` shows up to
  64 frames with addresses including the panic runtime itself,
  and any other value (including unset) shows up to 16 caller
  frames. Frames are symbolized against an embedded symbol table
  (nearest preceding defined function), so internal and stripped
  functions still name; inlined/tail-called frames may be absent,
  foreign (libc/seam) frames print `<unknown>`, and per-frame
  source lines are not provided (use `-g` + addr2line). On
  targets without `backtrace()` (Windows, or a libc without
  execinfo) the backtrace line reads
  `stack backtrace: unavailable on this target`. A second panic
  while one is being reported (e.g. inside the hook) traps
  immediately (SIGILL); that and the freestanding default halt
  are the only remaining bare-trap paths besides hardware faults.
- **S0.2** The complete list of operations that may panic at run time:
  integer `+ - *` overflow (signed and unsigned, S3.1); unary `-` of the
  minimum signed value (S3.2); integer `/` and `%` by zero (including
  `wrapping_div`/`wrapping_rem`) and ordinary `INT_MIN / -1`,
  `INT_MIN % -1` (S3.3, S3.7); shift count negative or
  `>=` bit width (S3.5); checked conversion out of range (S2.4, S2.5);
  array/slice/string/vector index out of bounds (S6.3); `substr` range
  out of bounds (S6.4); `alloc(n)` with `n < 1` (S6.2); dereferencing a
  pointer obtained by `ptr_offset` outside its allocation (S5.3, via the
  same bounds guard); allocation failure and vector/storage limit
  exhaustion (existing documented limits); `Result`/`Option` unwrap of
  the empty/error case (std library, with an assertion message);
  `assert` with a false condition, `panic(...)`, and
  `unreachable(...)` statements (S0.4); exhaustive `switch`/`match`
  reaching no arm (only via an invalid discriminant). Nothing else
  panics: in particular floating-point arithmetic never panics (S4).
- **S0.3** Compile-time rejects cover: type mismatch (including every
  implicit conversion, S2.1), literal out of range (S1.3), use after
  move/drop, borrow conflicts, raw-address exposure reaching a borrow
  (P0.1), unknown names, reserved names (`text_byte`, `text_part`,
  `text_join`, the `storage_*` intrinsics, and the `wrapping_*`
  arithmetic intrinsics), and resource-guard budgets (0.47). Diagnostics name the
  declaration, branch sites, edge, and a legal repair where applicable
  (P0.4).

- **S0.4** `panic();`, `panic(msg);`, `unreachable();`, and
  `unreachable(msg);` are terminal statements like `return`
  (following statements are rejected as unreachable, and they
  satisfy a function's missing-return check). `assert(cond);` and
  `assert(cond, msg);` require a `bool` condition; the message
  expression is evaluated **only** on the failure path. Messages
  are legacy `string` or f-string values (`String` users call
  `.to_string()`); expression-position panic is not provided.
  `panic`, `assert`, and `unreachable` are reserved names.
  `defer` of any of the three is rejected, as is any of the three
  inside an interrupt handler (checked-operation panics inside an
  interrupt still go to the panic runtime/hook and never return).
- **S0.5** A program may define the panic hook
  `function nix_panic_handler(reason:string,file:string,line:long long,col:long long,func:string,msg:string):void`
  at top level (exact signature; `msg` is null when there is no
  message). It is emitted unmangled so another unit can provide
  it at link time (the runtime emits a weak default definition
  that a strong definition in another unit overrides, so
  freestanding objects keep zero undefined symbols). Hosted, it
  runs after the panic message and task line, before the
  backtrace and exit 101. Freestanding, it is the only
  reporting path: the runtime calls it and then traps (halts)
  if it returns; the weak default does nothing, so with no hook
  the result is a bare trap/halt with no console assumption. A hook must not
  panic (S0.1 double panic) and, freestanding, is expected to
  halt itself (e.g. UART print + `wfi` loop in the demo kernel).
- **S0.6** A panic inside a fiber task (S6.11) prints the task id
  and, for `spawn_named`/`set_name` tasks, its name, then kills
  the whole process with exit 101. There is no per-task recovery
  or unwinding; isolation is by subprocess (the std/web
  supervisor restarts a panicked worker and logs exit 101 with
  the panic reason on the inherited worker stderr above its
  restart line).
- **S0.7** The non-panic path carries no added checks or stores:
  each checked operation keeps its existing conditional branch
  (branch weights 1/1000), retargeted to a cold panic block in
  the frontend; the C seed emits the same weighted branch with
  the panic block inline, not relocated (labelled deviation,
  item 29). Programs with no panic site emit no panic runtime,
  site constants, or symbol table. Evidence is sampled IR-text
  inspection of both drivers
  (`tests/item29_ir_inspection.py`) plus the emitted-shape
  model in `formal/rocq/theories/Closure29.v`; it is not a
  proof for all programs. Seed proven-index elision is weaker
  than the frontend's (checked cast + index kept for a range
  loop), also labelled in that suite.

## S1. Types and literals

- **S1.1** Integer types and widths (bytes): `char`/`signed char`/
  `int8_t` 1 (signed), `unsigned char`/`uint8_t` 1, `short`/`int16_t` 2,
  `unsigned short`/`uint16_t` 2, `int`/`int32_t` 4, `unsigned int`/
  `uint32_t` 4, `long` 8, `unsigned long` 8, `long long`/`int64_t` 8,
  `unsigned long long`/`uint64_t` 8, `size_t`/`intptr_t`/`uintptr_t` 8
  on x86-64 (S8). `char` is signed. `bool` is 1 byte, values `true`/
  `false` only. `float` is IEEE-754 binary32, `double` binary64.
  `string` is a pointer to NUL-terminated bytes (8 bytes); it is not a
  length-carrying type. The owned length-carrying type is `String`
  (`std/string.nx`, S6.9).
- **S1.2** An unannotated integer literal has no fixed type: it adapts
  to the type required by context (declaration, operand, argument,
  return) if it fits. A literal with a fractional part or exponent is
  `double`; suffix `f` makes it `float`. Integer suffixes (`5L`, `5u`)
  and digit separators (`1_000`) do not exist and are rejected.
  `0x` hex and `0b` binary literals exist; `0o` and leading-zero octal
  do not. Character literals `'A'` are `char` with the byte value;
  escapes `\n \\ \'` etc. work in char literals; `\0` is not a valid
  escape in string literals.
- **S1.3** A literal that does not fit its context type is rejected at
  compile time ("literal out of range"), including `let x:int =
  2147483648;` and `let c:char = 200;`. The negative minimum is
  expressible: `let x:int = -2147483648;` is accepted. A literal too
  large for 64 bits is rejected.
- **S1.4** Enum types are 4 bytes, align 4, underlying type `int`.
  Variants are numbered from 0 in declaration order; explicit variant
  values (`B=5`) do not exist, and payload variants do not exist
  (item 10 partial: sum types remain `Option`/`Result` classes,
  S6.7). Enums support `==`/`!=`, `switch`, and `match` only;
  arithmetic and ordering comparisons are rejected. Patterns
  (item 10, `tests/item10_checker.py`): in `switch` and in the
  frontend-only `match(subject, pattern: expr, ...)` expression,
  a pattern is a literal (decimal, `0x`/`0b`, char, `true`/`false`,
  qualified `Enum.variant`; a bare variant name is rejected naming
  the qualified form), an integer range `lo..hi` matching
  `lo <= subject < hi` (empty ranges rejected), `_`, or a binder
  name, which binds an immutable copy of the subject scoped to its
  arm (shadowing an outer name is a duplicate-variable reject).
  Or-patterns are comma-separated in `switch`, `|`-separated in
  `match`; binders/wildcards cannot join an or-list. Any arm may
  carry a guard `pattern if cond:`; the guard runs only when the
  pattern matches, must be `bool`, and may not consume, move, or
  expose an outer owner. Usefulness is exact for these subjects:
  enum/bool exhaustiveness names the missing variants/values
  (`non-exhaustive match: missing State.done`), integer subjects
  need a catch-all, guarded arms never cover, and an arm already
  covered by earlier unguarded arms — duplicate literal, range
  inside the union of earlier ranges, redundant `default`/binder
  after exhaustive coverage, any arm after a catch-all — is a
  compile-time reject, not a warning. Integer `switch` without a
  catch-all remains legal fallthrough. The C seed accepts only
  literal `switch` patterns (S9); binder/wildcard/guard/range and
  `match` are frontend-only, and seed-compiled source must not use
  them.

## S2. Conversions

- **S2.1** There are **no implicit conversions** — not even widening.
  `let b:int = a;` where `a:short` is a type-mismatch reject, as are
  mixed-sign or mixed-width binary operands and arguments. The only
  adaptation is literal fitting (S1.2).
- **S2.2** Binary operators require both operands to have the identical
  type (after literal fitting). `short + int`, `int + unsigned int`,
  `int + double`, and `bool + bool` are all rejected.
- **S2.3** Explicit conversion is written `(T)expr`. Converting to the
  same type is a no-op. Widening signed→signed, unsigned→unsigned, and
  unsigned→wider-signed preserves the value.
- **S2.4** Every other integer conversion is **checked**: if the value
  is not representable in the target type, it traps (S0.1). This
  includes narrowing (`(unsigned char)300`), sign change at the same
  width (`(unsigned int)-1`), and widening sign change
  (`(unsigned int)(short)-5`). In-range conversions yield the exact
  value. **[decision]** Checked conversion was already the behavior of
  both compilers; it is now normative rather than accidental.
- **S2.5** Float→integer conversion truncates toward zero and traps if
  the truncated value is out of range, or the input is NaN or infinite.
  Integer→float conversion rounds to nearest (IEEE round-to-nearest-even);
  precision loss is silent. `double`→`float` rounds to nearest and may
  produce infinity; it never traps. `float`→`double` is exact.
- **S2.6** `(bool)x` for numeric `x` is `x != 0` (NaN converts to
  `true`). `(int)true` is 1, `(int)false` is 0. `(char)n` is a checked
  conversion to signed 8-bit (S2.4).
- **S2.7** `(int)e` for an enum `e` yields its variant number. The
  reverse conversion `(E)n` does not exist and is rejected in both
  compilers. **[decision/fix]** Before 0.50 the seed accepted
  enum→int and the frontend rejected it; the frontend now matches the
  seed. Together with hex/binary literals (S1.2: the seed and
  `examples/buffer.nx` already used `0x`/`0b`, the frontend lexer
  rejected them; frontend now accepts, with the same range checks),
  these are the only semantics changes in 0.50.
- **S2.8** Casts involving `string`, records, classes, or callbacks
  (other than S2.7) are rejected. There is no pointer↔integer cast in
  safe code; pointer manipulation is S5.

## S3. Integer arithmetic

- **S3.1** `+`, `-`, `*` on integers are checked: overflow of the
  result type — signed or unsigned — traps. The operators never wrap
  and there is no promotion: `unsigned char` 250 + 10 traps rather
  than promoting to `int`. Wrapping is available only through the
  explicit intrinsics in S3.7.
- **S3.2** Unary `-` requires a signed type (negating unsigned is a
  reject) and traps on the minimum value. `~` is bitwise complement
  within the operand width. `!` requires `bool`.
- **S3.3** `/` truncates toward zero; `%` takes the sign of the
  dividend (`-7/2 = -3`, `-7%2 = -1`, `7%-2 = 1`). Division or modulo
  by zero traps; `INT_MIN / -1` and `INT_MIN % -1` trap.
- **S3.4** Comparisons are exact within the operand type; mixed-type
  comparison is rejected (S2.2), so there is no signed/unsigned
  comparison surprise.
- **S3.5** Shifts: the count must be `int` (other count types are
  rejected) and satisfy `0 <= count < width`; otherwise trap.
  `>>` is arithmetic for signed types, logical for unsigned.
  `<<` is a **bit-pattern shift**: bits shifted out are discarded and
  shifting into or through the sign bit wraps (`1 << 31` is
  `-2147483648`, `1073741824 << 1` is `-2147483648`, `-1 << 1` is
  `-2`); it does not trap on value overflow. **[decision]** This is
  the P0.5 observation, now normative: `<<` is the one arithmetic
  operator that wraps, because it is specified as bit manipulation
  (like Rust's `<<`), while `+ - *` are value arithmetic and trap.
  Note `unsigned char` 1 `<< 8` still traps, by the count rule
  (8 is not `< width` 8), not by value overflow. Consistent.
- **S3.6** Bitwise `& | ^` operate within the operand width. Operator
  precedence is exactly the C order, weakest to strongest:
  `||`, `&&`, `|`, `^`, `&`, `==`/`!=`, `<`/`>`/`<=`/`>=`,
  `<<`/`>>`, `+`/`-`, `*`/`/`/`%`, then prefix unary. All binary
  operators are left-associative. Examples: `1 << 2 + 1` is 8
  (shift binds weaker than `+`), `2 + 3 * 4` is 14, `1 | 2 & 3`
  is 3 (`&` stronger than `|`), and `1 & 3 == 3` groups as
  `1 & (3 == 3)` as in C — which the type rules then reject
  (integer `&` bool), so write `(1 & 3) == 3`. This table is
  normative and matches `bootstrap/rules.nx` `precedence()`;
  it was verified against the parser and a C oracle in Phase 3
  (tests/phase3_profiles.py) with no parser change. Compound
  assignment (`+=`), `++`/`--`, ternary `?:`, and assignment
  as an expression do not exist and are rejected.
- **S3.7** Explicit wrapping arithmetic (0.121) is provided by the
  reserved intrinsics `wrapping_add`, `wrapping_sub`, `wrapping_mul`,
  `wrapping_neg`, `wrapping_div`, `wrapping_rem`, `wrapping_shl`, and
  `wrapping_shr`. Both operands must have the same integer type (an
  integer literal takes the other operand's type, or the expected
  type); there is no implicit conversion, and bool/float/string/record
  operands are rejected. `add`/`sub`/`mul`/`neg` reduce the exact
  result modulo 2^width at the operand width, including unsigned
  negation. `div`/`rem` keep truncating division and dividend-signed
  remainder and still trap on a zero divisor; the signed minimum
  divided by -1 wraps to the minimum and its remainder is 0, instead
  of trapping as in S3.3. `shl`/`shr` mask the count modulo the width
  (so a count of 32 on `int` shifts by 0); `shr` is arithmetic for
  signed types and logical for unsigned. These intrinsics are the
  only wrapping value arithmetic: ordinary `+ - *`, unary `-`, `/`,
  and `%` keep their checked S3.1–S3.3 behavior. Both compilers
  implement S3.7 identically.

## S4. Floating point

- **S4.1** `float`/`double` arithmetic is IEEE-754 round-to-nearest-even.
  Division by zero yields ±inf, `0.0/0.0` yields NaN; nothing traps.
  NaN compares unequal to everything including itself; ordered
  comparisons with NaN are false. `-0.0 == 0.0` is true; `1.0/-0.0` is
  `-inf`. `%` on floats does not exist.
- **S4.2** Printing a float uses `%g` (6 significant digits): `0.1`
  prints `0.1`, `1.0/3.0` prints `0.333333`, `1e8` prints `1e+08`,
  infinities print `inf`/`-inf`, NaN prints `nan`. Print formatting is
  specified because tests and tools observe it; it is not a
  round-trip format.

## S5. Pointers and provenance

- **S5.1** Raw pointers `T*` exist only inside `unsafe` blocks and
  `extern` signatures. Taking an address (`&x`, `&a[i]`) exposes the
  owner (P0.1): while exposure is live, the owner cannot be borrowed,
  moved, or dropped on any path that can reach the exposure again,
  including loop back edges. `unsafe scoped` restores the pre-block
  exposure state. Returning a pointer to a local is rejected
  ("pointer returns forbidden" in the seed; frontend equivalent).
- **S5.2** There is no null literal and no pointer comparison
  (`p == q`, `p < q` are rejected). Pointers cannot be cast to or from
  integers in safe code. Provenance is therefore: a pointer value is
  only ever obtained from `&` of a live allocation or `ptr_offset` of
  such a pointer, or received from FFI (S7), where the caller is
  responsible.
- **S5.3** `ptr_offset(p, n)` computes `p + n` elements; forming an
  out-of-allocation pointer is not itself checked, but dereferencing
  it traps via the allocation bounds guard (probed: offset 100 into a
  2-element allocation traps on dereference). `ptr_diff(q, p)` yields
  the element distance. **[seed subset]** `ptr_offset`/`ptr_diff` are
  frontend-only.
- **S5.4** `volatile_load`/`volatile_store` and
  `mmio_read8/32/64`/`mmio_write8/32/64` are frontend-only unsafe
  operations for device memory: volatile (never elided or merged),
  null/alignment checked, forbidden in `unsafe scoped`;
  dereferencing an unmapped MMIO address faults in hardware
  (probed: `mmio_read32(0)` traps). Volatile does not imply a
  memory fence — use `asm` barriers. They are outside the
  ownership model: the programmer asserts the address is valid.
  `asm("...")` is a per-target whitelist (barriers/hints only);
  arbitrary asm text is rejected, other asm is linked glue.
  `string_addr(s)` is unsafe-only. See KERNEL.md.

- **S5.5** Inline assembly depth (0.101, widened item 15,
  frontend-only): `asm_i64`/`asm_i32`/`asm_f64`/`asm_f32`/
  `asm_void`/`asm_v4i32`/`asm_v4f32` and x86-gated `_x86`
  forms take a target template, constraint string and
  clobber string plus at most 8 constraint-typed inputs
  (`r` integer, `i` literal immediate, `x` FP/128-bit
  vector view, `m`/`=m`/`+m` bounds-checked memory operand,
  `{reg}` by register class; early-clobber `=&r`/`=&x`
  supported), unsafe-only, forbidden in `unsafe scoped`.
  Tied `+r`/`+x` first input is $1; displacement/index
  forms on memory operands reject (pass slice operands);
  `{ymm}`/`{zmm}` reject (128-bit vector asm only, generic
  SSE2 default). `_x86` forms type-check and evaluate
  arguments everywhere but emit no asm off x86-64 (value
  forms yield zero), so runtime-detected std paths fall
  back instead of failing to assemble; `target_is_x86_64()`
  is the safe compile-time probe. Clobbers are validated
  names; `asm_void`/`memory` imply sideeffect. Templates
  are validated (no quotes, backslash, >512 bytes,
  placeholder range, or control-flow mnemonics), so
  assembly cannot leave the CFG or skip cleanup. The
  whitelist `asm`/`asm_u32` (S5.4) is unchanged.
- **S5.6** Pointer/integer casts and byte arithmetic
  (0.101, frontend-only): `ptr_to_int`/`ptr_is_null` are
  unsafe-only; `ptr_byte_offset` is bounds- and
  alignment-checked (traps); `int_to_ptr` traps on null
  or misaligned addresses and yields a pointer with no
  bounds metadata (offsetting it rejects). `label`/`goto`
  are backward-only and accepted only with an identical
  binding table, enclosing label scope, and non-decreasing
  loop depth. `select_type` is compile-time type selection
  with C `_Generic` arm semantics. See CINTEROP.md.

## S6. Objects, layout, initialization, cleanup

- **S6.1** Layout is C-like natural alignment: each field is aligned to
  its type's alignment, struct alignment is the maximum field
  alignment, size is rounded up to alignment. Example: `struct { tag:
  unsigned char; value: unsigned int; }` has size 8, align 4,
  `offsetof(value)` 4. `packed struct` has alignment 1 and no padding
  (same fields: size 5, offset 1). Nested structs compose by the same
  rules. `string` fields are 8-byte pointers. `sizeof`/`alignof`/
  `offsetof` are compile-time constants. **[seed subset]** `offsetof`
  is frontend-only. Unions overlay all fields at offset 0; size is the
  largest field rounded to the largest alignment; reading a different
  field than last written reinterprets the bits and requires `unsafe`.
  Bit manipulation is via `bits(x, lo, width)` / `with_bits(...)`,
  not C bitfield declarations (rejected).
- **S6.2** Every variable must be initialized at declaration
  (`let x:int;` is a reject); there are no uninitialized reads and no
  field defaults (`x:int=5` in a struct/class is a reject) — constructors
  and struct literals initialize every field. `alloc(n)` requires
  `n >= 1` (zero or negative traps) and zero-initializes elements.
  **[decision]** `alloc(0)` trapping is kept: empty collections are
  `Vector<T>()`, and a zero-length raw allocation has no valid element
  address to expose. Globals/statics initialize in declaration order
  before top-level code that follows them; forward reference to a later
  global is a reject. `static let` locals initialize once and persist
  across calls. `thread_local let` is per-thread (frontend-only).
- **S6.3** Indexing `a[i]` on arrays, slices, vectors, and strings is
  bounds-checked and traps out of range, including negative indices
  and compile-time-constant indices. Fixed arrays `int[3]` have
  `len` 3. Struct assignment copies by value; structs have no `==`
  unless an operator is defined. Bounds-check elimination
  (0.122, frontend-only; `tests/bounds_elim.py`): in a
  `range(0, len(v)-k)`, `range(0, v.length()-k)`,
  `range(0, storage_count()-k)` or `range(0, N)` loop, and
  in a `while` loop whose whole condition is exactly
  `i>=0 && i<len(v)` (either order; `v.length()`,
  `storage_count()` and constant bounds likewise), and
  in a plain `while i<len(v)` loop whose immediately
  preceding statement assigns `i` a nonneg constant
  (`i=0;` / `let i:long long=0;`), an
  access indexed by `i+j` with `j<=k` (`v[i+j]`, `s[i+j]`,
  `v.at(i+j)`, `v.set(i+j,x)`, `storage_get/set(i+j)`,
  fixed-array `a[i+j]` when the bound plus `j` fits,
  constant `a[k]`) omits the redundant guard — and for
  `Vector.at/set` the call — only when a whole-body
  prescan proves nothing can shrink the container or move
  the induction variable on any iteration (no closure,
  `unsafe`, `defer` or nested function, no shadowing,
  container mentioned only in non-shrinking forms; a
  mutable container must be an unescaped local/parameter,
  and storage bodies may contain no other calls). The
  bound must end the range/condition exactly
  (`range(0, len(v)+1)` is not proven). Item 9 widenings, same obligations: exact constant `range(lo,…)` with lo>0 (the lo token sequence is re-verified, so `range(0-1,…)` is not proven and traps), negative offsets `i-j` only when j<=lo, up to six pure call-free statements between a while induction init and its loop, and a nested loop that does not assign the induction variable; scalar `Vector.at/set` inline with the guard retained when unproven, and `v.at(i).field` loads the field borrowed from the bounds-checked element address (assignment through it is rejected). A while variable
  may only be assigned `i=i+<positive const>` as a
  statement with no nested loop in the body, and accesses
  after the first assignment are not proven. Semantics
  are unchanged: every unproven access keeps its guard
  and traps with exit 101, and proven accesses are in
  range by construction. Global/aliased containers are
  not proven.
- **S6.4** Strings: `concat`, `substr(s, lo, hi)` (traps out of range),
  `len`, `==`/`!=` by content; ordering comparison `< > <= >=` is
  byte-wise strcmp order (0.76, both compilers); `+` does not exist.
  String literals are NUL-terminated byte strings and never
  interpolate; only `f"..."` interpolates (frontend-only, S9).
- **S6.5** Cleanup is deterministic and lexical. `defer` captures its
  argument values at the defer statement (snapshot: later reassignment
  of the variable does not change the deferred call) and runs at scope
  exit in LIFO order. Deferred calls and destructors share one
  cleanup stack per scope: at scope exit they run in exact reverse
  registration/declaration order, interleaved (probed:
  `defer 50; let t; let u; defer 51; return` runs 51, u, t, 50;
  model: `formal/cleanup_order.smt2`). Cleanup runs on every exit
  path — fallthrough, `break`, `continue`, `return` — exactly once;
  moved-from and dropped bindings are not cleaned up again (double
  drop and use-after-move are compile-time rejects). Returning a value
  by `move` transfers cleanup responsibility to the caller. Switch
  cases do not fall through. A trap (S0.1) runs no cleanup.
- **S6.6** Evaluation order: function arguments and binary operands
  evaluate left to right (probed with side effects). `&&`/`||`
  short-cirnuit. This is normative, not unspecified.

- **S6.7** Move-only collection elements (0.53, P1 item 4; frontend
  only, S9). A resource type — a class with a destructor, a
  `Vector<T>`, `Option<T>`, `HashMap<K,V>`, `Result<T,E>`, or a record
  with a resource field — may be the element of a storage-backed
  collection: `Vector<Ticket>`, `Vector<Vector<int>>`,
  `HashMap<string,Ticket>`, `Option<Ticket>`. Ownership transfers,
  never copies: `push`, `set`, `put`, `replace`, `some`, and resource
  parameters take ownership, written `v.push(move x)` for a named
  owner (naming it without `move` is a copy reject) or implicitly for
  a temporary/resource-returning call. `move` is also a direct
  argument, constructor-field, and annotated-declaration expression;
  moving a copyable value consumes its binding uniformly. Growth and
  `reserve` relocate elements by byte copy; no destructor runs for
  relocation. `set`/`put`-replace/`replace` destroy the replaced
  element exactly once. Transfer out is `pop`, `swap_remove`,
  `remove` (shift), `Option.take`, `HashMap.take`; copy-out access
  (`at`, `get`, `unwrap`, `unwrap_or`, `value_at`, `get_or`,
  `HashMap.remove` on a move-only value) is a compile-time reject —
  there is no peek that copies a move-only element. `clear` and
  collection destruction destroy remaining elements exactly once in
  reverse index order. Discarding a transferred-out resource result
  is a reject. HashMap keys remain copyable integer/string only.
  `Vector<int[]>` is not representable: `int[]` is an allocation
  owner, not a first-class element type; wrap it in a class.
  Resource parameters are owners: destroyed at function exit
  (after body locals and defers) unless moved onward or returned.
- **S6.8** Allocator failure (0.53 audit, `tests/alloc_race.py`).
  Every allocation site checks for a null result and traps (S0.1):
  `alloc`, plain-vector growth, builtin hashmap growth, storage
  growth/`reserve`, and the text arena behind `concat`/`substr`, in
  both compilers, including through a `--custom-allocator` whose
  `nix_rt_calloc`/`nix_rt_realloc` return null. A failed `realloc`
  leaves the old block owned and untouched until the trap; no site
  dereferences null, partially constructs, or double-frees on the
  failure path. Because a trap runs no cleanup (S0.1), heap-audit
  leak reporting does not apply after an allocation trap — the
  process is dying by definition. The audit allocator's
  `NIX_HEAP_LIMIT` byte ceiling is distinct: exceeding it aborts
  with a message (SIGABRT), it does not simulate allocator null.
  `NIX_HEAP_FAIL_AT=n` in audit builds makes the nth allocation
  return null for fault injection; unset/0 disables it.

- **S6.9** Owned length-carrying strings (0.61, `std/string.nx`,
  `tests/strings.py`; frontend-only, seed subset S9). `String` is a
  move-only class beside `string`: `string` remains the
  NUL-terminated C-string view at FFI boundaries and in all
  pre-0.61 programs, whose meaning and IR are unchanged. `String`
  stores bytes (UTF-8 text as its UTF-8 bytes; no codepoint
  semantics) with a stored length: `length()` O(1), `byte_at(i)`
  O(1) bounds-checked trapping out of range, `append`/`append_byte`/
  `append_repeat` amortized growth (reserve at least 1.5x needed;
  no arena-retained intermediates). Embedded NUL bytes are ordinary
  content. Ownership is S6.7 move-only: no implicit copy, `clone()`
  is the explicit copy, destruction frees exactly once,
  `Vector<String>` and `HashMap<string,String>` work, HashMap keys
  remain copyable integer/`string` only. `append(text)` /
  `String.from(text)` read a C string with one `strlen`;
  `append_owned`/`equals_owned` consume their argument (move-only
  parameter, so self-append cannot alias). `substring` is a copying
  slice with trapping bounds; borrowed index-range views are
  S6.23 (0.122).
  `equals_text`/`equals_owned` compare content and length; `hash()`
  is a shift/xor mix of content and length (equal content+length,
  equal hash). `to_string()` copies into the legacy text arena and
  traps on embedded NUL, which a C string cannot represent; the
  copy is arena-retained, so convert once at a boundary, not in a
  loop. Allocator failure during growth traps per S6.8.

- **S6.10** Closures (0.77, `tests/closures.py`; frontend-only, S9).
  A literal `closure [mut|once] [captures] (params):ret { body }`
  captures explicitly with typed modes `copy`/`move`/`borrow`/
  `borrow_mut`/`rec`; undeclared capture, duplicate capture and
  shadowing a capture are rejects. An inferred literal is a unique
  environment record inline (no allocation, direct call); it is
  copyable only for Fn with copy/borrow captures of copyable types,
  otherwise move-only. Fn calls take a const receiver, FnMut a
  mutable receiver, FnOnce consumes its named binding and destroys
  the environment after the call. A named type `closure [mut|once]
  Name(params):ret;` is an erased fat value `{call, cleanup, env,
  own}`: conversion from a literal/environment where the named type
  is expected allocates the environment once on the heap, calls are
  indirect, and cleanup destroys captures exactly once (assignment
  replacement, scope exit, collection destruction, once-call).
  Mode widening Fn -> FnMut/FnOnce and FnMut -> FnOnce is allowed
  with an exact signature match; narrowing is a reject. `move`
  capture consumes the original; `copy` of a move-only type is a
  reject. `borrow` observes later scalar mutation and cannot
  escape (named conversion, return, field/collection store, named
  parameter are rejects; the borrowed resource cannot move/drop
  while the closure is live). `borrow_mut` is exclusive: accessing
  the captured binding while the closure is live is a reject until
  `drop(closure)`. Recursion is `[rec name:Named]` with a
  non-owning self reference, cleaned up exactly once. No closure
  globals/statics, no deferred closure calls, no closure types in
  namespace modules or separate-units mode; erased closures require
  a hosted or custom allocator. `closure` and `__nx_` names are
  reserved.

- **S6.11** Async fibers (0.78; M:N + preemption 0.115,
  `std/async.nx`, `tests/async.py`, `tests/concurrency.py`;
  frontend-only, S9). A task is a `closure once` job on its own
  mmap stack (default 64 KiB, `spawn_stack` 4 KiB..8 MiB) with a
  PROT_NONE guard page below it. Default scheduling is FIFO
  cooperative on one worker OS thread (0.78 behaviour);
  `async_set_workers(n)`/`NX_ASYNC_WORKERS` (1..64) runs an M:N
  pool with per-worker deques, a global queue and work
  stealing; spawn is legal from any task/OS thread and tasks
  may migrate (captures `Send`, shared state `Sync`, S6.12).
  Context switch is a callee-saved-register asm routine on
  x86_64 Linux and ucontext on other Linux architectures. The
  seam is Linux-only: Windows/macOS return -ENOSYS. Preemption
  (default on, 10 ms quantum, SIGURG timer thread) switches a
  task out only when the interrupted PC is in
  compiler-generated (`mini_*`) code identified from the
  program's own ELF symtab; seam/libc/FFI code is never
  preempted mid-operation, a stripped binary reports
  preemption unavailable and stays cooperative, and
  `NX_ASYNC_PREEMPT=0`/`async_set_preemption` disables it.
  Mutex/RwLock owner identity inside a task is the task,
  stable across migration. Spawn consumes the closure fat record
  `{call, cleanup, env, own}` (32 bytes, layout pinned by tests):
  `call(env)` runs the body and `cleanup(env)` runs exactly once
  afterwards, or instead when the task is cancelled before it
  starts; borrow captures cannot escape into spawn (S6.10
  rejects). Cancellation is cooperative: the flag is observed at
  yield/sleep/channel/select/join/fd-await points, which return
  status 1; defer/destructor cleanup then runs on the task stack
  exactly as on normal return. There is no preemption and no
  stack-unwinding kill. A panic (S0, with task id/name in the
  message) or guard-page fault in a task kills the process;
  in-process isolation is not provided.
  Channels are typed handles to seam state: capacity 0 is
  rendezvous (send completes only when a receiver takes the
  value, direct handoff), capacity > 0 is a bounded FIFO ring
  (send parks while full). Payloads transfer by byte copy of
  `sizeof(T)` with the sender slot zeroed on success, so `T` must
  be trivially relocatable and zero-drop safe; on
  cancel/timeout/closed the sender slot is untouched and dropped
  by its frame exactly once. Close wakes all waiters; receivers
  drain buffered values before observing closed (status 3).
  Select is receive-side multi-way with a timeout arm and
  rotating scan start; send-side select is not provided.
  `AsyncSelectSet<T>` is the reusable borrowed form (build
  once, `select`/`try_select` per call, no Vector clone);
  `async_select(chans.clone(), ms)` remains. Parked-stack
  copying (0.122, x86_64 Linux): above 8192 live tasks a
  shallow parked task (used stack <= 2048 bytes;
  channel-send parks excluded) has its used stack copied
  to the heap and its stack pages returned to the OS,
  restored to the same address on dispatch, so a parked
  task costs the copy instead of a resident 4 KiB page;
  `async_set_stack_copy(false)`/`NX_ASYNC_STACK_COPY=0`
  opts out. Dereferencing a raw `addr_of` stack address
  from another task while its owner is parked is UB (the
  page faults back zeroed).
  `AsyncScope` joins its tasks; join timeout cancels and waits a
  second budget; scope destruction cancels and joins (a task
  that never awaits blocks it). Deadlock — parked tasks with no
  timer or fd waiter — is reported (`run` returns 1), never
  spun on. `addr_of(place)` (unsafe, reserved) returns the
  integer address of a binding, field, element or array/vector
  descriptor; the address is valid only while the binding is
  live and unmoved, misuse is UB. Storage descriptors are
  `{ptr, len, cap}` (24 bytes, pinned by tests).

- **S6.12** Send/Sync proof (0.79, `std/sync.nx`,
  `tests/send_sync.py`; frontend-only, S9). `Send` (ownership
  may move to another thread/fiber) and `Sync` (a shared borrow
  may be used from several threads) are compiler-known marker
  traits, auto-derived: scalars/bool/floats/enums/callbacks are
  `Send + Sync`; a record derives from every field including
  storage element and base (cycles coinductively); generic
  records from their type arguments; inferred closure
  environments from captures (`borrow` never `Send`, `Sync`
  iff the borrowed type is; `borrow_mut` neither; copy/move/rec
  by capture type; FnMut/FnOnce never `Sync`). Legacy `string`
  is neither (untracked raw view; owned `String` derives). A
  type parameter satisfies a marker only under a `T: Send` /
  `T: Sync` bound, verified at instantiation. Named closure
  types carry declared markers (`closure [mut|once] [send]
  [sync] Name(...);`); erasure into a marked type checks the
  captures, unmarked named closures are neither. Checked
  boundaries: fiber spawn and `async_main` (job `Send`),
  channel payload both directions (`AsyncChannel`/`WebChannel`/
  `PyQueue`/`PyLifoQueue`, `async_select<T:Send>`), thread
  spawn callbacks/constructors. Diagnostics name the boundary
  and the offending field/capture/type argument. Derivation is
  overridden only by explicit impls: positive
  `unsafe impl[<T:bounds>] Send|Sync for Type[<args>];`
  (unsafe required, bounds checked per instantiation) or
  negative `impl ... !Send|!Sync ...;`; one impl per type and
  trait; `--audit-send-sync` lists every impl with its source
  file and lint L011 flags positive impls in user code.
  `std/sync.nx` types: `Mutex<T>`/`RwLock<T>`/`AtomicLong`/
  `AtomicBool`/`Arc<T>` are the `Sync` interior-mutability
  types with the bounds in LANGUAGE.md; `Rc<T>`/`Local<T>`/
  `RawPtr<T>` are `!Send + !Sync`; `Cell<T>`/`RefCell<T>` are
  `!Sync`. Copy-out `get()` on these wrappers rejects move-only
  payloads at the call site (S6.7 shape). Not covered, stated
  honestly: raw statics (S7.3/S7.4, `--strict-threads`),
  integer addresses (`addr_of`/`string_addr`), FFI callbacks
  retained by C, and any `unsafe impl` that lies — the audit
  list is the record. Item 10 coherence: an impl must declare
  exactly the type's parameters (arity mismatch is a reject, so no
  type argument escapes checking), impl parameter bounds other
  than `Send`/`Sync` are rejected instead of ignored, duplicate
  impl parameters are rejected in every position, negative impls
  for enums and callbacks are honoured, type names share one
  namespace across struct/enum/callback/interface and the builtin
  bound names, and a generic record's `implements` list is
  validated at declaration (unknown or duplicate interface
  rejected even if never instantiated). There is still no orphan
  rule: any module may impl for any type, with whole-program
  one-impl-per-(type,trait) coherence and the audit list as the
  record. No lifetime-parameterized cross-thread
  borrows and no guard types exist yet.

- **S6.13** List/dict literals and indexing (0.89,
  `bootstrap/frontend_literal.nx`, `tests/literals.py`;
  frontend-only, S9). `[a, b]` is `Vector<T>` and `{k: v}` is
  `HashMap<K,V>`; the types come from the expected type when
  known (annotation, parameter, return, field, outer element),
  else from the first element/key/value (integer literal
  infers `long long`, float `double`, string `string`, bool
  `bool`; a float first element admits later integer literals
  as `double`). Empty literals without an expected type, and
  any later element/key/value of a different type, are compile
  errors naming both types; there is no heterogeneous or
  implicit-conversion form. Dict keys are integer/`string`
  only (S6.7); duplicate keys replace, as `put`. Evaluation is
  left to right and desugars to the old form exactly:
  constructor into a slot, then `push`/`put` per element in
  source order (annotated literals construct before evaluating
  elements, inferred literals evaluate the first element first
  to learn its type). The canonical let-bound literal therefore
  emits byte-identical IR to constructor + `push`/`put`
  statements modulo source-offset string names (parity test in
  `tests/literals.py`); other positions (return, argument,
  assignment, element) materialize one aggregate load at the
  consumption point. Ownership is S6.7 unchanged: elements
  transfer in (`move` for move-only), the literal value is a
  move-only resource needing a direct binding/return/argument,
  assignment to a resource binding stays a reject, and a
  temporary literal consumed by a method call or index is
  destroyed exactly once after the use (a record result becomes
  the new temporary). A discarded literal statement (`[1, 2];`,
  `[1].push(2);`) destroys the temporary once. Indexing
  `xs[i]`/`m[k]` on a bound, field-held, captured or temporary
  `Vector`/`HashMap` reads through `at`/`get`: negative vector
  indices wrap from the end, out-of-range panics
  `index out of bounds`, a missing dict key panics
  `key not found` (exit 101, S0); `xs[i] = v`/`m[k] = v` write
  through `set`/`put` and require a mutable receiver. Index
  reads copy out, so move-only elements/values reject at the
  index site. No slicing, comprehension, set literal, or
  heterogeneous tuple form exists.

- **S6.14 Context and structured concurrency (0.92).**
  `std/context.nx` `Context` is a clone-sharing handle:
  cancellation/deadline/values propagate parent to
  descendant, first cancel wins and records the cause,
  `err()` is 0 live / 1 cancelled / 2 deadline. The ambient
  context is per fiber task / per OS thread and is only
  changed by explicit set/clear or spawn/dispatch wrappers.
  Cancellation is cooperative: it is observed at context
  checks, channel/select/sleep ctx forms, and client ctx
  forms (err 1004/1005); code that never checks cannot be
  stopped. Errgroup `wait()` returns the first non-zero
  task code and that error cancels the group context.
  `--race` instruments emitted code with ThreadSanitizer;
  it reports executed-path data races and does not change
  program semantics otherwise (RACE.md).

- **S6.15 Unified database/sql (0.93).** `std:sql` is a
  library contract, not language semantics: arguments are
  typed `SqlValue` and always bound by the driver wire
  layer (never interpolated); `?` placeholders translate
  to PostgreSQL `$n` outside single quotes; NULL scans
  into non-null targets error 2001; pool limits/lifetimes
  and migration checksums behave as DATABASE.md states.
  Context forms observe S6.14 cancellation (err
  1004/1005); a connection that saw a context error is
  discarded, never pooled.

- **S6.16 Encoding (0.94).** `std:encoding` is a library
  contract, not language semantics: values are explicit
  trees (no reflection); JSON marshal rejects NaN/Inf
  (err 3001) and escapes as Go does; gob output is the
  real wire format for the documented subset and decodes
  in Go (type ids sequential from 64, labelled); CSV/XML/
  multipart readers validate with the error classes in
  ENCODING.md. Streaming decoders return `none` for
  incomplete input and never guess at partial values.

- **S6.17 TLS + ACME (0.95).** `std/tls.nx` and
  `std/tls_acme.nx` are library contracts, not language
  semantics: verification is on by default and
  `insecure_skip_verify` is the only opt-out; invalid
  policy (version range, suite names, mTLS require
  without CA) errors 3601 before any handshake; SNI
  selection is exact, then one-label wildcard, then
  default (or strict alert); cert reload affects new
  handshakes only; ACME errors are 3701-3704 with the
  server problem text in `last_error`. TLS crypto is
  OpenSSL via the labelled seam (TLS.md). Evidence scope
  (item 29): interoperability with the real OpenSSL
  `s_server`/`s_client` tools on loopback with locally
  generated certificates, plus ACME issuance against the
  labelled local fake ACME server
  (`tests/item29_tls_acme.py`, `tests/tls.py`). No public
  CA, live external ACME endpoint, real domain, or
  production certificate is claimed; that external
  evidence remains owed by the owner.

- **S6.18 Observability (0.96).** `std/slog.nx`,
  `std/metrics.nx`, `std/trace.nx`, `std/trace_otlp.nx` and
  `std/health.nx` are library contracts, not language
  semantics: slog levels/attrs/handlers render Go's JSON and
  text shapes (err 3801 level text); metrics render the
  Prometheus text exposition format with duplicate/invalid
  registration as err 3901-3905, never a panic; trace
  propagation is W3C traceparent/tracestate/baggage (err
  4001 invalid carrier), sampling is parent-based by
  default, ended spans queue on the provider for explicit
  OTLP/HTTP JSON flush (err 4002 exporter); health verdicts
  follow OBSERVABILITY.md (err 4101 unknown check). The
  `std:py/` import alias was removed in 0.96 (S9).

- **S6.19 Testing (0.97).** `std/testing_core.nx`,
  `std/testing_bench.nx`, `std/fuzz.nx`, `std/coverage.nx`
  and `std/httptest.nx` are library contracts, not
  language semantics: registration is explicit (no test
  discovery), fatal/skip stop assertions without
  unwinding, parallel tests run on OS threads with
  Send-checked captures, benchmark allocs/op comes from
  seam allocator counters (err-free; -1 unavailable is
  reported as such), fuzz failure is a non-zero target
  code with ddmin minimisation (err 4201-4203), coverage
  points are explicit (no compiler instrumentation) with
  Go coverprofile text, httptest binds loopback only
  (err 4301-4302). A panic in user test code is process
  death (S6 panic contract), not a test failure.

- **S6.20 Formal ownership model (0.102, `formal/`,
  `tests/formal_ownership.py`).** The binding state machine
  behind S6.5/S6.7/S6.10/S6.11/S6.12 — Owned/Moved/Dropped/
  Cleaned, shared/mutable borrow counts, closure captures,
  cleanup obligation, defer/destructor scope-exit phases,
  fiber spawn, Send/Sync guards — is formalized in SMT-LIB
  (`formal/ownership.smt2`, `formal/send_sync.smt2`) with
  machine-checked theorems (z3): no use-after-move/drop, no
  aliasing mutable borrow, cleanup exactly once on terminal
  paths with obligation transfer on move/capture/spawn,
  borrow escape impossible, defers exactly once before
  destructors, spawn requires Send and sharing requires
  Sync, and Send/Sync derivation sound/complete for records
  with constructor/capture rules. Conformance tests compare
  model verdicts against the compiler on generated operation
  sequences and observe exactly-once destruction at runtime.
  This is a verified **model**, not a compiler proof: branch
  joins, generics, collections, unsafe/FFI and codegen are
  outside it (formal/README.md states the scope). No language
  or stdlib change; the proof check skips labelled when no
  z3 is obtainable on the box.

- **S6.21 Formal compiler tranche (0.108, `formal/`,
  `tools/translation_validate.py`,
  `tests/formal_compiler.py`).** Extends S6.20 without
  claiming a verified compiler: `formal/core_semantics.smt2`
  formalizes the checked-i32 core (trap iff out of range /
  zero divisor / INT_MIN/-1, progress, determinism, branch,
  environment update, sequencing, while variant; 16 z3
  theorems); `formal/branch_join.smt2` formalizes the
  branch/loop join checker against the ownership model
  (strict join equality sound and complete w.r.t. the model,
  mixed joins and loop move/drop rejected, cleanup and
  defer/destructor phase preserved; 12 theorems) — joins
  were outside the 0.102 model. Per-program translation
  validation for the core subset compares an independent
  reference semantics, the emitted IR lowering shape and
  executed output/trap; out-of-subset programs are labelled,
  never passed. Conformance expands to branch-join templates
  and two-binding sequences. No language or stdlib change;
  generics, collections, unsafe/FFI, codegen below IR and
  the C seed remain outside the formal scope.

- **S6.22 Group borrowing / churn (0.117, frontend-only;
  `formal/group_borrow.smt2`, `tests/valen_group.py`).** Inside a
  `borrow_mut` block the owner name is locked, but a further
  `borrow`/`borrow_mut` of the owner joins the same alias group:
  mutable aliases coexist, writes through one are visible through
  the others, and no alias is invalidated by mutation. Churn stays
  forbidden while any alias is live: owner drop/move, and a live
  slice (child-group view) at a reborrow (precise-lifetime
  shortening still applies). Joining `borrow_mut` from a shared
  borrow is rejected (no upgrade); a shared group alias is const.
  Aliases remain lexical and cannot escape or be moved out. The C
  seed does not implement group joining (seed divergence, like
  closures). Formal model: 8 z3 theorems G1-G8 (invariant, churn
  impossible under alias/slice, alias write invalidates nothing,
  join requires exclusive group, no upgrade, reborrow blocked by
  live slice, cleanup exactly once); verified model, not a
  compiler proof. `--diag-json` is a diagnostic rendering option
  only and changes no verdicts. Call-site `noalias` is emitted
  only on fresh caller-allocated sret/indirect ABI buffers, proven
  by construction; declaration/definition sides and all other
  pointer parameters stay unannotated. Item 10 precise lifetimes:
  a slice whose view and owner are both declared inside the
  innermost loop body ends implicitly at a last-use conflict
  (fresh bindings each iteration); a view or owner from outside
  the loop, a later use, an escape, or a pending defer still
  rejects. Mirrored in the C seed (`src/ownership.h`).

- **S6.23 Borrowed views and TempArena (0.122, std-only;
  `std/vector.nx`, `std/string.nx`, `std/arena.nx`,
  `tests/views_arena.py`, bench `tests/bench_views_arena.py`).**
  `BorrowedView{lo,hi,generation}` is a copyable index-range
  view over a live owner; it holds no pointer and owns nothing.
  `Vector.view/view_all/view_slice/view_length/view_indices/
  view_set/view_reverse` and arity overloads `at(view,i)`,
  `get(view,i)`, `clone(view)` (copy-out names, so the
  move-only copy-out reject applies unchanged) plus
  `String.view*` (byte_at/equals_text/starts_with_text/hash/
  find_byte/substring/to_string) access a subrange without
  cloning the collection or substring-copying, and without
  consuming the owner (receiver is borrowed). Safety does not
  rest on the view being well-formed: the owner re-validates
  the range against its current length at every access, so a
  forged view or a view made stale by shrinking traps instead
  of reading out of bounds. Vector/String views are live views
  (generation 0, unchecked): they observe element mutation.
  There is no compile-time lifetime tie to the owner and the
  per-element bounds check remains; what is removed is the
  subrange copy and the consumption. `TempArena`
  (`std/arena.nx`) is the explicitly scoped recyclable text
  arena: `checkpoint()`/`rewind(mark)` (LIFO, stale or
  out-of-order marks trap) truncate one owned buffer while
  keeping its capacity, and bump an epoch so every view taken
  before the rewind traps rather than reading recycled bytes;
  `reset()` likewise. `materialize(view)` (owned String) and
  `view_to_string(view)` (legacy copy) are the explicit
  escapes that survive rewind. The legacy monotonic string
  arena itself is unchanged and cannot be rewound safely (a
  legacy `string` is an untracked raw view, S6.9): `concat`/
  `substr`/`to_string()` results and `HashMap<string,...>`
  keys are still retained until exit. Churn code should build
  in TempArena or a cleared/truncated owned String and
  convert once at a boundary.

- **S6.24 Must-use Result (0.122, frontend-only;
  `tests/must_use_result.py`).** A fallible call returning
  `Result<T,E>` (`std/outcome.nx`, recognized by the
  instantiated type name) must not be silently discarded as a
  bare expression statement: `fallible();`, `box.get();`,
  `Box.make();`, a generic or closure call, `defer fallible();`
  and transfer-out forms (`v.pop();` where the element is a
  `Result`) are compile-time rejects whose diagnostic names
  the legal fates — bind and check (`is_ok`/`is_err`/`unwrap`),
  return/propagate, or discard explicitly with
  `let _ = fallible();` (`let _name = ...;` is the established
  explicit form). Literal statements that would destroy a
  `Result` unchecked (`[fallible()];`, `[fallible()].pop();`,
  `[fallible()].length();`) reject the same way, while a
  checked chain (`[fallible()].pop().is_err();`) is legal.
  Bare discard was already rejected before 0.122 as a move-only
  resource result (S6.7); S6.24 makes the rule intentional,
  Result-specific, and closes the literal path, which
  previously compiled. Passing a `Result` as an argument is an
  explicit transfer — the callee owns checking it, and must
  use it there. A named binding or parameter that is never
  referenced (`let ignored = fallible();`,
  `function sink(r: Result<T,E>)` with no use of `r`) is also
  rejected, at the declaration, when its scope or body ends;
  `_`-prefixed names (`let _ignored = ...;`, `_r` parameters)
  are the explicit discard forms alongside `let _ = ...;`.
  Any reference counts as use — check, return, transfer,
  closure capture or `drop(...)`, including in a conditional
  arm — so only a never-referenced binding is rejected at
  scope exit. Plain assignment to a `Result` binding or
  parameter (tranche D) is the one reference that does not
  count by itself: overwriting a live value that has not
  been referenced yet is rejected at the assignment, naming
  the binding, while overwriting after a check/transfer (the
  retry pattern `while r.is_err() { r=fallible(); }`) is
  legal and the new value is tracked unchecked again;
  `_`-prefixed names overwrite freely. The assignment target
  lookup does not mark the binding used, but a reference in
  the right-hand side (`r=sink(move r);`) does. Field, element
  and closure-capture assignment of a `Result` remains a
  move-only reject, so no unchecked overwrite is possible
  there. In-tree std discard sites were renamed
  to the `_`-prefixed form in 0.122 (semantics unchanged).
  The C seed has no classes/storage collections, so `Result`
  itself is outside the seed subset (S9); there is no seed
  parity to keep for this rule. No `main()` is required:
  top-level statements keep Python-like simplicity, and the
  rule applies there exactly as in a function body.

- **S6.25 Module-private visibility (item 29, frontend-only;
  `tests/item29_module_private.py`).** In a plain
  (non-namespace) module, a top-level declaration may be
  marked `private`: `private function` (including generic
  and `const function`), `private class`/`struct`/`packed
  struct`/`union`/`enum`/`callback`/`closure`/`interface`/
  `abstract class`, and `private static|global|thread_local|
  const` storage. A private name resolves only inside its
  own file; importing modules cannot reference it (unknown
  name at compile time), and the same private name in two
  modules coexists. Implementation is a per-file rewrite to
  a reserved mangled name (`nxpriv<module>_<name>`); spelling
  an `nxpriv<digit>` name in source is rejected by both
  compilers, so the mangled form cannot be forged. Member
  and field names are not renamed; a local binding or
  parameter shadowing a private name in the same file, a
  private name inside an f-string, and a duplicate
  private/public definition are rejected. `private extern`
  does not exist (the extern name is the link symbol; seam
  externs remain callable only inside `unsafe`). `public`
  in a plain module is still rejected (namespace units keep
  their existing public/private machinery). Separate-unit
  compilation (`--separate`) rejects module-private
  declarations; there is no friend/package visibility, so
  helpers shared across std modules (e.g. `synci_*`) remain
  public. Diagnostics inside a private-using file may show
  the mangled name. The C seed rejects module-private
  explicitly (S9) rather than treating it as public.

## S7. FFI and threads

- **S7.1** `extern function name(args): ret;` declares a C function.
  Calling it requires an `unsafe` block. `string` passes as
  NUL-terminated `char*`; pointers pass as-is; scalars pass by value
  with C ABI for the target (S8). There are no variadic externs
  (rejected), so `printf`-style APIs need a fixed-arity wrapper.
  `callback Name(args): ret;` declares a function-pointer type;
  `Name(fn)` wraps a Nox function, `invoke(cb, args)` calls it, and
  callbacks may be passed to C. The C side must not retain Nox pointers
  beyond the call unless the API contract says so — provenance (S5.2)
  is the caller's responsibility across FFI.
- **S7.1c** Identical extern redeclaration is deduplicated
  (item 28-E): the same `extern function` name declared again
  with the same canonical signature (parameter names and type
  aliases such as `long long`/`int64_t` do not matter) is
  accepted and emits one declaration, so std modules that each
  declare a shared host symbol can be co-imported. A conflicting
  signature is `conflicting extern signature`; an extern that
  collides with a definition (either order) remains
  `duplicate function`. Both frontends implement this.
- **S7.1a** FFI-safe types (verified by `tests/abi.py`, P1 item 2).
  At an `extern` or `callback` boundary only these types are allowed:
  `int`, `unsigned int`, `long long`, `unsigned long long`, `float`,
  `double`, `string` (parameter only, as `char*`), callback types,
  and `void` results. The seed additionally allows raw pointers
  (`T*`) in extern signatures; the frontend has no pointer annotation
  syntax there. Everything else is rejected at the boundary:
  `bool`, `char`, `short`, enums, classes by value,
  `Vector<T>`, slices, fixed arrays, `string` results, and variadics.
  Structs by value cross with full aggregate coercion (0.81, S7.1b).
  The rejected types have no direct C equivalent; pass a wider
  scalar, scalar fields, or a pointer instead. **[fix]** Before 0.51 the frontend also rejected
  `float`/`double` at this boundary while the seed accepted them;
  both now accept them.
- **S7.1b** Library-mode exports (`--lib`) are the reverse boundary:
  C calls Nox functions as `mini_<name>` (frontend) or `nx_<name>`
  (seed). Scalar parameters/results of every width, `bool`, enums,
  `string` parameters, and callback parameters cross correctly on
  x86-64 (executed both directions in `tests/abi.py`). Structs by
  value cross with per-target aggregate coercion (0.81): SysV
  eightbyte classification (MEMORY = byval/sret), AAPCS64 HFA and
  indirect >16B, Win64 1/2/4/8B-or-pointer, RISC-V LP64D FP pairs,
  AAPCS32 hard-float. Nested, packed, union, and >16-byte shapes are
  included; classes, closures, and resource records remain rejected
  at the boundary (no C counterpart). Executed both directions on
  x86-64, aarch64/riscv64/armv7 under qemu-user, Win64 under Wine;
  macOS targets compile-only with the same lowering.
- **S7.2** Atomics (frontend-only): `atomic_load`, `atomic_store`,
  `atomic_fetch_add`, `atomic_fetch_sub`, `atomic_exchange`,
  `atomic_compare_exchange`, `atomic_fence`, each taking a pointer
  obtained in `unsafe` and a memory-order argument. Valid orders:
  `relaxed`, `acquire` (loads/fence), `release` (stores/fence),
  `acq_rel` (read-modify-write/fence), `seq_cst` (all). An invalid
  order for the operation (e.g. `atomic_store` with `acquire`) is a
  compile-time reject. Semantics are the LLVM/C++ memory model for the
  named order. **[seed subset]** The seed has no atomics.
- **S7.3** Threads are via `std/threads.nx`: `parallel_run(count,
  Worker(fn))` runs `fn(index)` on worker threads and returns only
  after all workers finish (join is implicit); nonzero return reports
  invalid count or creation error, and some workers may already have
  run. `mutex_lock/unlock/try_lock(slot)` operate on numbered global
  mutex slots; `thread_yield()` yields. There is no spawn-without-join
  API. Data races on non-atomic shared memory are a program error:
  the ownership/exposure rules prevent sharing owners across the
  callback boundary except through statics, and statics accessed from
  workers must be atomic (S7.2) or mutex-protected. Since 0.79
  the spawn callback itself must be `Send` (S6.12) and shared
  state should cross as `Mutex`/`Arc`/`AtomicLong` handles or
  channel payloads, which are machine-checked; raw statics are
  still specified-but-not-machine-checked without
  `--strict-threads` — stated honestly.

- **S7.4** Thread shutdown and race checking (0.53 audit).
  `parallel_run` validates count (1..256) and worker before starting
  any thread: an invalid count returns EINVAL (22) with no workers
  run. Every started worker is joined exactly once before return,
  including when a later creation fails (the creation errno is
  returned after joining those already started); a join failure
  aborts. There is no detached thread and no live worker after
  `parallel_run` returns, so program exit never races a worker.
  Mutex slots are 0..63 error-checking mutexes: an out-of-range
  slot, double unlock, or relock by the holder aborts (SIGABRT).
  With `--strict-threads`, any access to shared mutable static
  storage from a worker is a compile-time reject (atomic or
  `thread_local` required; mutex protection alone does not satisfy
  the strict checker). Without it, a raw static race is specified
  program error (S7.3), not machine-checked.

- **S7.5** Remaining-C interop (0.101, CINTEROP.md):
  atomics cover 8/16/32/64-bit integers plus
  `atomic_fetch_and/or/xor` (S7.2 orders unchanged).
  Variadic externs remain rejected (S7.1); `std/cinterop.nx`
  provides varargs both directions (Nox->C printf family,
  <=4 staged arguments, format mismatch is caller-contract
  UB as in C; C->Nox via the seam's real variadic
  `nx2_c_variadic`, <=16 extracted values, `%n`/unknown
  conversions rejected before callback), checkpoint
  (setjmp equivalent: nested <=8, owner-contained per
  task/thread since item 28-F so cross-fiber, cross-thread
  and post-migration jumps return -EINVAL, cleanup inside
  the body does not run on jump, no signal-mask saving),
  and POSIX signal capture
  (async-signal-safe counter + self-pipe, block/unblock/
  masked, SIGKILL/SIGSTOP rejected, Windows -ENOSYS).
  C bitfield declarations remain rejected (S6.1);
  `std/bit.nx` signed helpers are checked. `nx cheader`
  translates a C header subset to bindings, reporting
  skipped constructs with reasons.

## S8. Target dependence

- **S8.1** Per-target verified matrix (P1 items 2-3, `tests/abi.py`,
  `tests/cross.py`, scoped summary `tests/item29_targets_matrix.py`;
  native Windows/macOS execution is external evidence still owed
  and skip-labelled there, never a pass):
  - **x86-64 Linux: executed both directions.** `sizeof`/`alignof`/
    `offsetof` for all scalars, natural/packed/nested/mixed/large
    structs, and a union match the host C compiler at runtime;
    C-calls-Nox and Nox-calls-C argument passing (small ints, `bool`,
    enum, `float`/`double`, 64-bit ints, 10-argument register+stack
    spill, mixed int/float classes), callbacks both directions,
    `string` as `char*`, and eightbyte-shaped struct by value/return
    (S7.1b) all execute correctly at `-O0` and `-O2`. Pointers,
    `size_t`, `long` are 8 bytes; `char` is signed; little-endian.
  - **AArch64: executed (qemu-user + qemu-system virt boot).**
    Layout constants match `clang -target aarch64-unknown-linux-gnu`;
    `long`/`size_t` are 8 bytes; `char` is unsigned; float arguments
    use FP registers. Hosted static executables linked against a
    glibc sysroot run the cross corpus (arithmetic, collections,
    cleanup, atomics, trap) with x86-64-identical output; the
    freestanding boot image prints the serial marker on the PL011
    UART and exits via semihosting.
  - **ARMv7: executed (qemu-user + qemu-system virt boot).**
    Layout constants match `clang -target armv7-unknown-linux-gnueabihf`;
    width changes verified at runtime: `long`, `size_t`, pointers
    are 4 bytes, `double` alignment 8, `char` unsigned; hard-float
    VFP ABI. Cross corpus output matches x86-64 (widths excepted);
    boot image prints the serial marker and exits via semihosting.
  - **RISC-V 64: executed (qemu-user + qemu-system virt boot).**
    Layout constants match `clang -target riscv64-unknown-linux-gnu`;
    `long`/`size_t` are 8 bytes; `char` is unsigned; lp64d
    double-float ABI. **[fix]** Before 0.51 RISC-V objects were
    soft-float, which cannot link against the `riscv64-linux-gnu`
    C ABI. Cross corpus output matches x86-64; boot image prints
    the serial marker on the 16550 UART and exits via the SiFive
    test device.
  - **Windows x86-64 (`windows`, `x86_64-pc-windows-gnu`): object,
    link and Wine execution verified; native smoke not verified**
    (P2 item 4, `tests/platforms.py`). COFF object emission from both
    compilers; Win64 calling convention (RCX/RDX/R8/R9) in emitted
    assembly, matching clang `-target x86_64-pc-windows-gnu`
    reference; LLP64 widths (`long` 4 bytes, `size_t`/pointers 8,
    `char` signed). PE executable linked through the bridge with a
    mingw driver, imports KERNEL32/msvcrt; corpus output under Wine
    9.0 equals the Linux golden. DLL linked from a Nox library
    object, `mini_*` exports inspected, loaded and called under
    Wine. The gnu (mingw) triple is used, not msvc: the Win64
    calling convention is identical, but CRT/import-library evidence
    is mingw-only and no MSVC link is claimed.
  - **macOS x86-64 (`macos`) and arm64 (`macos-arm64`): object and
    link verified; execution and native smoke not verified** (P2
    item 4, `tests/platforms.py`). Mach-O object emission from both
    compilers; SysV (RDI/RSI/RDX/RCX) and AAPCS64 (X0-X3) argument
    registers and leading-underscore symbols in emitted assembly,
    matching clang darwin reference; `long`/`size_t` 8 bytes,
    `char` signed on x86-64 and unsigned on arm64. Mach-O
    executables (both architectures) and a dylib link with
    `ld.lld -flavor darwin` against an authored `libSystem.tbd`
    stub (no Apple SDK). Linking through the driver requires an
    explicit `NIX_MACOS_CC`; without it the driver rejects with a
    labelled error instead of faking a link.
  Evidence is emulator/Wine/stub-link only: no physical hardware,
  native Windows, or native macOS has run Nox code. Aggregate
  by-value ABI (S7.1b) is executed on x86-64/qemu/Wine as labelled
  there; macOS execution remains unverified.
- **S8.2** Resource limits (4 MiB combined source, 256 modules, guard
  budgets, specialization budget) are implementation limits with
  located diagnostics, not language semantics; they are documented in
  README.md and may change without a semantics change.

## S9. Seed subset divergences (enumerated)

Item 10 patterns are frontend-only: binder/wildcard/guard/range
patterns and the `match(...)` expression are rejected by the C
seed, which accepts literal `switch` patterns only (including
`0x`/`0b`, now agreed with the frontend). The `..` range token
and the number-lexing rule that a `.` joins a number only before
a digit are mirrored in both lexers. Loop-local slice shortening
(S6.22) is mirrored in the seed; if-guard narrowing (S6.3) and
the coherence rejects (S6.12) are frontend-only because bounds
elision and `impl` already are.

0.122 must-use Result (S6.24) is frontend-only: `Result<T,E>`
is a storage-backed class, which the C seed does not implement
(below), so the seed rejects `std/outcome.nx` programs entirely
rather than accepting a discarded `Result`.

Item 29 module-private visibility (S6.25) and the
checkpoint checker gate (S7.5) are frontend-only: the C
seed rejects top-level `private`/`public` with
`module-private visibility requires the frontend compiler
(seed subset, SEMANTICS S9)` and rejects reserved
`nxpriv<digit>` names, rather than treating private
declarations as public. `std/cinterop.nx` checkpoint
programs were already outside the seed subset.

0.101 remaining-C forms are frontend-only: the C seed
rejects the `asm_*` forms, `ptr_to_int`/
`ptr_is_null`/`ptr_byte_offset`/`int_to_ptr`, `label`/
`goto`, `select_type`, the new atomic widths/ops, and
`std/cinterop.nx` (which needs the frontend + seam).

0.90 renames `std/py/` to `std/nx/` (host seam
`std/nx_host.c`). The old `std:py/` import spelling, and a
relative path canonicalizing under `std/py/`, was a
deprecated alias (extended through 0.95) and is removed in
0.96: the frontend and `nx` launcher reject it with a
message naming the `std:nx/` replacement. The C seed rejects
`std:` imports and these modules entirely, as before.

0.89 list/dict literals and Vector/HashMap indexing are
frontend-only: the C seed rejects `[1, 2]` and `{"a": 1}` at
parse time (`expected identifier`), and the storage-backed
collections they build were already frontend-only below.

0.79 Send/Sync proof is frontend-only: the C seed rejects
`impl` declarations and `closure send`/`sync` markers, and
`std/sync.nx` requires the frontend; seed-compiled programs get
no marker checking (S6.12). The seed binding guard `MAX` in
`src/nix.c` was raised 327680 -> 524288 for the new frontend
layer, following the 0.43/0.47 precedents; this only widens a
resource limit, it changes no accepted program's meaning.

0.78 async fibers are frontend-only: `std/async.nx` builds on
closures and the `addr_of` intrinsic, both rejected by the C
seed; the seam itself is hosted Linux only (Windows/macOS
-ENOSYS, S6.11).

0.77 closures are frontend-only: the C seed rejects `closure`
syntax; programs using closures require the frontend compiler.

0.76 print/f-strings: Python-style `print` (variadic typed
arguments, `sep`/`end`/`file=stdout|stderr`/`flush`, deferred
capture) is mirrored in the C seed with the same semantics; the
seed lowering caps a new-form print at 64 positional arguments.
F-strings (`f"..."`) are frontend-only: the seed rejects them at
lex time with `f-strings require the frontend compiler (seed
subset, SEMANTICS S9)`. Plain strings never interpolate in either
compiler. F-string fields require hosted executable mode in the
frontend (dynamic text arena); literal-only f-strings are static.
Default conversion matches `print`: bool is `true`/`false`, float
is `%g`. Legacy string ordered comparison (`< > <= >=`, strcmp
order) is implemented in both compilers.


The C seed (`nixc`) is a bootstrap subset. It agrees with the frontend
on S1–S4 integer/float/conversion/panic rules, including the S0
panic message format, exit 101, backtrace toggle, hook, and
`panic`/`assert`/`unreachable` statements (differentially tested in
`tests/semantics.py` and `tests/panic.py`; f-string panic messages
remain frontend-only with the seed f-string rejection above), and on
straight-line ownership. It does not
implement: classes/destructors, `drop`/`end_view`/`unsafe scoped`/
defer-in-all-positions, `offsetof`, `ptr_offset`/`ptr_diff`, atomics,
volatile/MMIO, `thread_local`, mutable `global let`, storage-backed
move-only collections (S6.7), or generic
instantiation diagnostics. Programs using those are frontend-only.
Any other frontend/seed disagreement on a program both accept is a bug
in one of them; P0.5 and this tranche found none besides S2.7 (fixed).
