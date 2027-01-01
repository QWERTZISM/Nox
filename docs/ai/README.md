<!-- SPDX-License-Identifier: MIT -->
# Developing in Nox — onboarding for AI agents (and humans new to Nox)

This document is self-contained: an agent given only this file (plus
[AGENTS.md](../../AGENTS.md)) can start writing, building and testing
Nox programs. Everything code-shaped below was compile-verified with
the shipped driver `Nox driver 0.122.0 (LLVM 19.1.1)` unless labelled
a fragment. When in doubt, the compiler is the oracle: write the
sample, build it, run it, paste the real output. Never present
invented syntax as Nox.

Nox 0.122.0 is the first public release: audited and verified with
proof reports (see [../verification/REPORT.md](../verification/REPORT.md)),
**not Stable/1.0 and not a verified compiler**. Licence: MIT.

## 1. The language in one verified program

Build from the repository root so `std/…` imports resolve:

```sh
./nxc-self build sample.nx -o sample && ./sample
```

```nox
import "std/vector.nx";
import "std/hashmap.nx";
import "std/outcome.nx";

function add(a: int, b: int): int { return a + b; }
function twice<T>(value: T): T { return value; }

class Point {
    public let x: int;
    public let y: int;
    public constructor(x: int, y: int) { self.x = x; self.y = y; }
    public const function sum(): int { return self.x + self.y; }
}

defer print("deferred");
let x: int = add(20, 22);
print(x);                       // 42
print(f"x is {x}");             // x is 42
for i in range(0, 3) { print(i); }   // 0 1 2 (i is long long)
let xs = [1, 2, 3];             // needs std/vector.nx import
print(xs.length());             // 3
print(xs.at(1));                // 2, bounds-checked
let p = Point(1, 2);
print(p.sum());                 // 3
let m = HashMap<string, int>();
m.put("a", 7);
let found = m.get("a");         // Option<int>, bind directly
print(found.unwrap_or(-1));     // 7
let r = Result<int, string>.ok(5);
print(r.unwrap());              // 5
print(twice<int>(9));           // explicit type arguments required
let base: int = 40;
let f = closure [copy base: int] (v: int): int { return v + base; };
print(f(2));                    // 42
// deferred                     (defer runs last, LIFO)
```

## 2. Syntax rules that differ from your priors

- Keyword is **`function`**, never `fn`. Top-level statements run in
  order; **no `main` is required and `fn main()` is rejected**.
- Bindings are name-before-type: `let x: int = 1;`,
  `const limit: int = 10;`, inference `let name = "nox";`.
- Conditions take no parentheses: `if x < 2 { … } else { … }`.
  There is no `else if`; nest. `while cond { … }`,
  `for i in range(0, 5) { … }`.
- Semicolons terminate statements. `//` line comments only; no block
  comments, no `+=`, no `++`, no ternary — all verified rejected.
- Operators follow exact C precedence:
  `|| && | ^ & ==/!= </>/<=/>= <</>> + - * / %`, prefix `- ! ~`.
- Literals: `0x2A`, `0b101010`, `'A'`, f-strings `f"x is {x}"`.
- Types: C scalars (`int`, `long long`, `double`, `bool`, …),
  `string` (view), owned `String`, `Vector<T>`, `HashMap<K, V>`,
  `Option<T>`, `Result<T, E>`. No null; use `Option`.
- Classes: `public let`/`private let` fields, `public constructor`,
  methods have **no explicit `self` parameter** (`self` is implicit;
  `const function` for non-mutating). Interfaces via
  `class C implements I { … }`. Structs: `struct Point { x: int; }`.
- Generics need explicit type arguments at call sites: `twice<int>(9)`.
  Bounds: `function f<T: Send>(v: T)`. Enum payload variants do not
  exist (verified rejected); `Option`/`Result` are the sum types.
- Closures declare captures explicitly:
  `closure [copy base: int] (v: int): int { … }`, also `move`,
  `borrow`, `borrow_mut`, `closure mut`, `closure once`.
- `defer` takes a statement: `defer print("bye");` — not a block.
- Pattern matching: `switch` and `match(subject, pattern: expr)` with
  literal / `Enum.variant` / `lo..hi` / `_` / binder / or / guard
  patterns; exhaustiveness is checked with missing witnesses.

## 3. Semantics you must not violate

- **Checked arithmetic**: overflow, division by zero and
  out-of-bounds access panic definedly (exit **101**, message with
  source location). Wrapping only when explicitly requested
  (`wrapping_add`, …). Verified: `2147483647 + 1` panics, never wraps.
- **No implicit conversions.** Casts are `(type)expr` and checked.
- **Must-use `Result`**: ignoring a `Result` is a compile error;
  discard explicitly with `let _ = fallible();`. Resource results
  need a direct binding or return — `print(m.get("a").unwrap_or(-1))`
  is rejected; bind first, then use (see sample above).
- **Ownership**: values move with `move x`; use-after-move,
  double-move, use-after-drop and double-drop are compile errors.
  `borrow v as view { … }` / `borrow_mut v as edit { … }` scope
  loans; cleanup (destructors, `defer`) runs exactly once, LIFO.
  Cleanup does **not** run on panic.
- **Send/Sync** are derived and checked at compile time; thread and
  async captures must be Send. `unsafe impl Send for T;` is an
  explicit, audited assertion, never a default.
- **`unsafe` / `extern`**: FFI declarations are
  `extern function dup(fd: int): int;` and calls happen inside
  `unsafe { … }`. Keep unsafe narrow, documented and counted; safe
  code must never segfault, and forged-handle patterns are rejected
  by private constructors in the stdlib.
- **Effects are inferred, not annotated**: `nx effects` reports
  fs/clock/network/env/random/process/unsafe/ffi/io transitively;
  unknown/unsafe/extern counts as top, never pure. There is no
  `needs`/`fails` syntax — do not invent it.
- **Derive** is a comment expanded to checked-in code:
  `// derive: eq, hash, clone, debug` then `nx derive`. No macros,
  no reflection.
- Async has no spawn syntax: `runtime.spawn(closure once …)`.
  Structured concurrency lives in `std/task_scope.nx`.

## 4. Standard library map (306 modules)

| Area | Path | Count | Contents |
|---|---|---|---|
| Core | `std/*.nx` | 163 | vector, hashmap, string, outcome, async, threads, json, http, crypto helpers, testing |
| Python-named | `std/nx/*.nx` | 94 | `std:nx/…` modules mirroring familiar Python names (json, re, csv, socket, ssl, sqlite3, …) |
| Web | `std/web/*.nx` | 21 | HTTP server/client stack, router, sessions, WebSockets |
| UI | `std/nui/*.nx` | 28 | Nui component library (~210 kinds), pure Nox, software-rendered |

Finding APIs: generated page per module under
[../reference/](../reference/index.md) (`api-std-*.md`, searchable
index `search-index.json`), grouped overview in
[../official/stdlib.md](../official/stdlib.md), and `nx doc`.
Import forms: `import "std/vector.nx";` for core modules,
`import "std:nx/<name>";` for the nx namespace — check the
module's API page or an example before guessing a name. List literals
require `std/vector.nx`; `HashMap` requires `std/hashmap.nx`;
`Result`/`Option` helpers require `std/outcome.nx`.

## 5. Build, run, test

```sh
./nxc-self --version                 # driver + LLVM version
./nxc-self check prog.nx             # type/ownership check only
./nxc-self build prog.nx -o prog     # native binary (hello = 6,120 B)
./nx check|build|run|test            # project tooling (Python 3.11+)
./nx fmt|lint|effects|derive|doc|lsp
make selfhost-check                  # stage2 == stage3 byte-identical
make test                            # full gate, 171 suites, 172 invocations
python3 tests/structure.py           # layout guards (53 checks)
```

Targets: Linux native (verified), Windows cross-built + Wine
(native owed, needs user-supplied `libLLVM.dll`), macOS Mach-O
x86_64+arm64 cross-built unsigned/unexecuted (native owed), WASM
(`--target wasm32`, hello verified in headless Chrome), embedded
AVR/MSP430/Cortex-M, Linux kernel driver under QEMU, GPU SPIR-V
software correctness. Evidence levels per target:
[../official/targets.md](../official/targets.md). Do not upgrade a
target's evidence level in prose.

## 6. Project structure

`bootstrap/` Nox frontend+driver and C bridge · `src/` C17 seed ·
`std/` library + C host seams · `tools/` Python tooling ·
`tests/` one Python file per suite · `examples/` runnable demos ·
`formal/rocq/` proofs · `docs/` official/handbook/reference ·
`website/` static site · `projects/` sample apps · `evidence/`
audit records. Full contract: [../../STRUCTURE.md](../../STRUCTURE.md).
Source files cap at 1,200 lines; snake_case names.

## 7. Common agent hallucinations — do not produce these

`fn main()`, `fn`, `let mut`, `println!`, `Vec<T>`, `String::from`
(use `String.from`), `self` parameters, `else if`, `+=`, ternary,
block comments, mandatory effect annotations, macros, payload enums,
`nox` CLI / `.nox` files (it is `nx` / `.nx`), claiming Stable,
claiming a verified compiler, claiming native Windows/macOS
execution, inventing stdlib function names, and quoting benchmark or
gate numbers you did not read from the evidence records.

## 8. Verification workflow for your change

1. Reproduce first: failing test or sample before the fix.
2. Smallest change; syntax/simplicity unchanged unless a bug requires.
3. Compile-verify every sample you write into docs or replies.
4. Run affected suites, then structure/docs gates; full `make test`
   for compiler/stdlib changes. Report exact pass/fail/skip counts.
5. Selfhost byte-identical and hello 6,120 B are guardrails.
6. State what was **not** run. Honest labels beat green headlines.

Contribution rules, including AI disclosure and review:
[../../CONTRIBUTING.md](../../CONTRIBUTING.md). Architecture:
[../technical/README.md](../technical/README.md).
