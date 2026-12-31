# `std/result.nx`

Import: `import "std/result.nx";` (or the `std:` form where documented in STDLIB.md/NUI.md/WEB.md).

Declarations: 6 top-level, 0 methods.

- `struct OptionalInt` — `struct OptionalInt { present: bool; value: long long; }`
- `struct ResultInt` — `struct ResultInt { ok: bool; value: long long; error: int; }`
- `function some_int` — `function some_int(value: long long): OptionalInt { return OptionalInt(true, value); }`
- `function no_int` — `function no_int(): OptionalInt { return OptionalInt(false, 0); }`
- `function value_or` — `function value_or(item: OptionalInt, fallback: long long): long long {`
- `function io_result` — `function io_result(count: long long): ResultInt {`
