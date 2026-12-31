#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""c2nix -- a C-to-Nox transpiler for a defined C subset (subset version 1).

Usage:
    python3 tools/c2nix.py INPUT.c [-o OUT.nx] [--report REPORT.json] [--main]

Exit status: 0 on success; 2 on any construct outside the subset below
(the error is printed to stderr as ``file:line:col: unsupported: ...``
and no output file is created); 1 on usage / I/O errors.  When ``-o`` is
omitted the output path is INPUT with its suffix replaced by ``.nx``.
``--main`` states that the file is a program: a defined C ``main`` is
always emitted as a Nox function and called from top-level statements,
with its return value passed to ``set_exit_code`` so the process exit
code matches C (``argc``/``argv`` are built from Nox ``argc()``/``arg()``).
Without ``--main`` the same entry call is still emitted when ``main`` is
defined; the flag is accepted for explicitness.

THE DEFINED C SUBSET (anything else is a located error, never a guess)
-----------------------------------------------------------------------
Preprocessor:
  #include <stdio.h|stdlib.h|string.h|stdint.h|stdbool.h|math.h|stddef.h|
            limits.h|ctype.h|assert.h|errno.h|time.h|inttypes.h>
            (recorded and mapped; the headers are not read)
  #define object-like and function-like macros (token substitution with
            rescanning; no # stringize, no ## paste, no variadic macros)
  #undef, #ifdef, #ifndef, #if, #elif, #else, #endif (integer constant
            expressions with defined()), #error (located error if taken),
            #pragma once (ignored).  Other directives / headers: error.
Types (LP64 model: long and pointers are 64-bit, char is signed):
  void, _Bool/bool, char, signed/unsigned char, short, int, long,
  long long and unsigned variants, float, double, size_t, ptrdiff_t,
  int8_t..int64_t, uint8_t..uint64_t, intptr_t, uintptr_t,
  struct Name { ... } / typedef struct, union (address-backed, below),
  enum (lowered to int; enumerators become static const int),
  typedef of any supported type, pointers T* (labelled unsafe),
  fixed arrays T[N], multidimensional arrays, arrays of structs,
  struct fields that are arrays, flexible array members, VLAs.
  NOT supported: function pointers, long double, _Complex, _Atomic,
  bitfields, packed/aligned attributes, typeof, _Generic.
Declarations:
  globals (scalar/struct/array, with initializers), locals, parameters,
  static locals (scalar and aggregate), static globals, const, volatile
  (accepted, treated as plain -- a reported divergence), register/auto/
  inline/restrict (accepted, ignored), prototypes, definitions,
  recursion and mutual recursion, pass-by-value structs, pointer
  parameters, array parameters (decay to pointer), designated and
  nested brace initializers, compound literals, string-initialized
  char arrays.  extern variables and K&R definitions: error.
Statements:
  blocks, declarations, if/else, while, do-while, for, switch/case/
  default INCLUDING non-empty fallthrough (emulated with a state flag),
  break, continue, return, expression statements, empty statements,
  backward goto/label (forward goto is an error: Nox goto is
  backward-only), _Static_assert.
Expressions:
  integer literals (decimal/hex/octal/binary, u/l/ll suffixes), float
  literals (incl. hex float, f suffix), character literals, string
  literals (adjacent concatenation, escapes incl. hex/octal/\\u),
  unary - + ! ~, prefix/postfix ++/--, & and * (unsafe), casts,
  binary arithmetic/bitwise/shift/comparison/logical operators,
  ternary ?:, assignment and compound assignment (+= -= *= /= %= &=
  |= ^= <<= >>=), comma operator, sizeof(type)/sizeof expr, _Alignof,
  offsetof, struct member . and ->, array subscript, calls.
  C integer promotions and usual arithmetic conversions are tracked
  and emitted as explicit Nox casts (Nox has no implicit conversions).
Libc mapping (each use is listed in the report; unmapped calls error):
  printf/fprintf(stdout|stderr)/sprintf/snprintf -- format subset
    %d %i %u %x %X %o %c %s %p %f %F %e %E %g %G %% with flags
    - + space # 0, field width, precision, length modifiers
    hh h l ll z t j.  No %n, no * width/precision.
  puts, fputs(stdout|stderr), putchar, fputc(stdout|stderr), getchar
  strlen, strcmp, strncmp, strcpy, strncpy, strcat, strncat, strdup,
    strchr, strrchr, strstr, memchr (byte-loop helpers, unsafe)
  strtok, strtok_r (stateful byte-loop helpers, unsafe: they modify
    the buffer in place; strtok keeps its scan position in static
    state, so a NULL first argument continues the previous token
    scan, and strtok_r keeps it in the caller's saveptr instead)
  memcpy, memmove, memset, memcmp (byte-loop helpers, unsafe)
  malloc, calloc, realloc, free (extern malloc with a size header;
    free is a documented no-op leak -- the Nox frontend reserves the
    free/calloc/realloc/memcpy extern names, so they cannot be bound)
  abs, labs, llabs, atoi, atol, atoll, atof, strtol, strtoll,
    strtoul (clamps above LONG_MAX), strtod, system
  exit, abort, assert (prints and aborts), rand, srand, time
  sqrt pow fabs floor ceil sin cos tan asin acos atan atan2 exp log
    log10 fmod fmin fmax round trunc (+ float f-suffixed forms),
    isnan/isinf as (x != x) / magnitude tests
  isdigit isalpha isalnum isspace isupper islower isxdigit isprint
    isgraph isblank iscntrl ispunct toupper tolower (inline range
    tests returning glibc's values)
  NULL, EOF, EXIT_SUCCESS, EXIT_FAILURE, RAND_MAX, INT_MAX and the
    other <limits.h> constants, SIZE_MAX, M_PI and friends, true/false.
  NOT mapped (located error): all FILE* I/O (fopen/fread/fflush/...),
    qsort and other callback APIs, atexit, setjmp, signal, getenv
    (the frontend reserves that extern name), errno as lvalue.

HOW C CONCEPTS ARE LOWERED TO Nox (verified against ./nxc-self)
----------------------------------------------------------------
The Nox frontend has no pointer type in parameter/return/field
position and no array parameter syntax, so every C pointer is lowered
to an ``unsigned long long`` address (labelled UNSAFE in the output
banner and the report).  Dereferencing emits an annotated scalar
pointer temporary inside ``unsafe { ... }``:
``let c2nix_p1: int* = int_to_ptr(addr); let t: int = *c2nix_p1;``
Address-of emits ``let c2nix_p1: int* = &x; ptr_to_int(c2nix_p1)``.
Pointer arithmetic is explicit address arithmetic scaled by sizeof.
NULL is 0; pointer comparison is address comparison.  A null deref
traps (int_to_ptr rejects 0); an out-of-bounds deref has no bounds
metadata and may fault -- both are reported as UB risks.

Representable structs (scalar/pointer/nested-struct fields) become
real Nox structs; fixed arrays of scalars become real Nox fixed
arrays.  Aggregates Nox cannot spell (array fields, arrays of
structs, multidimensional arrays, unions, globals that are structs
or arrays, static-local aggregates, VLAs) are malloc-backed address
storage with field/element access at computed offsets, labelled
unsafe.  Globals are Nox ``static let``; non-literal global
initializers and aggregate globals are set up by a generated
``c2nix_init_globals()`` called before ``main``.  Enums lower to int.
Ternary, comma, assignment-as-value and postfix ++/-- lower through
hoisted temporaries.  ``for``/``do-while`` continue semantics and
switch fallthrough are emulated with one-shot loop wrappers and
flags where Nox control flow differs (Nox ``break`` inside ``switch``
breaks the enclosing loop, so a C switch-break is never emitted as a
bare Nox break).

SEMANTIC DIVERGENCES (all reported per site in the JSON report)
---------------------------------------------------------------
* Unsigned arithmetic wraps exactly as in C (wrapping_add/sub/mul/
  neg/shl/shr).  Signed overflow is UB in C but traps (exit 101) in
  Nox: signed + - * and unary - stay checked and are reported.
* Division/remainder by zero and INT_MIN / -1 are UB in C, trap in
  Nox.  Shift counts outside [0, width) are UB in C; wrapping shifts
  mask the count.  Signed left-shift overflow wraps (bit pattern
  preserved) instead of being UB.
* Narrowing and sign-changing integer conversions truncate modulo
  2^width exactly as C does for unsigned targets (masking formulas,
  because a plain Nox cast would trap); signed narrowing uses the
  usual two's-complement truncation (implementation-defined in C).
* Float-to-integer conversion out of range is UB in C, traps in Nox.
* Uninitialized locals/globals are zero-initialized (C leaves locals
  indeterminate); reported.
* free() is a no-op: memory leaks, addresses are never reused.
* printf %g/%e/%f use Nox f-string formatting (Python-style specs);
  %a is not supported.  %p prints 0x-prefixed hex ((nil) for null,
  matching glibc).
* Evaluation order is left-to-right (C leaves much of it unspecified).
* volatile is ignored; assert aborts after printing to stderr.

The JSON report contains: source, subset_version, unsafe_sites,
pointer_arithmetic, ub_risks, divergences, libc_mapped, functions,
lines_in, lines_out (plus includes).  Every output file starts with a
banner comment counting the unsafe sites.
"""

# The implementation lives in the c2nix_pkg package next to this
# file (split mechanically by section so every source file stays
# under the 1,200-line structure cap); this shim preserves the
# exact CLI and the exact subset docstring above.  See
# c2nix_pkg/__init__.py for the module map.

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from c2nix_pkg.common import SUBSET_VERSION, Unsupported  # noqa: F401
from c2nix_pkg.driver import main as _main
from c2nix_pkg.driver import transpile  # noqa: F401  (re-exported)


def main(argv):
    return _main(argv, __doc__)


if __name__ == "__main__":
    sys.exit(main(sys.argv))
