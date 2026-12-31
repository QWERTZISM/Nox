# Panic, assert, unreachable (0.80)

Normative rules: SEMANTICS.md S0. Summary:

- Checked-operation failures (overflow, division by zero,
  division overflow, shift count, cast, index/slice bounds,
  allocation failure/capacity, pop from empty, bit range,
  embedded NUL, MMIO null/unaligned), `assert(false)`,
  `panic(...)`, `unreachable(...)`, and exhaustive
  `switch`/`match` with an invalid discriminant print

  ```text
  panic: <reason>[: <message>]
    at <file>:<line>:<col> in <function>
    task: <id> [(<name>)]
  stack backtrace:
    0: <function> (+0x<offset>)
  ```

  to stderr and exit **101** (hosted). Locations are
  statement-granular. No unwinding, destructors, `defer`
  bodies, or libc `atexit` handlers run; stdio is flushed.
- `NIX_BACKTRACE=0` disables the backtrace; `=full` shows up
  to 64 frames with addresses including the panic runtime;
  any other value (including unset) shows up to 16 caller
  frames. Symbolization uses an embedded symbol table
  (nearest preceding defined function): internal/stripped
  functions name correctly, inlined/tail-called frames may be
  absent, foreign frames print `<unknown>`, per-frame source
  lines are not provided. Windows/libcs without
  `backtrace()` print `stack backtrace: unavailable on this
  target`.
- `panic`/`unreachable` are terminal statements; the assert
  message (string or f-string) is evaluated only on failure.
  The names are reserved; `defer` of them and use inside
  interrupt handlers are rejected. Expression-position panic
  is not provided.
- Hook: top-level
  `function nix_panic_handler(reason:string,file:string,line:long long,col:long long,func:string,msg:string):void`
  (exact signature, `msg` null without a message), emitted
  unmangled; another unit may provide it at link time (weak
  default definition, strong override). Hosted it runs
  after the message/task line, before backtrace and exit.
  Freestanding it is the only reporting path; the runtime
  traps (halts) if it returns, and with no hook the default
  is a bare trap/halt. Panicking inside the hook traps.
- Fiber tasks: the message includes task id and
  `spawn_named`/`set_name` name; the process dies (no
  per-task recovery). The std/web supervisor restarts a
  worker that exits 101 and logs the panic; the reason is on
  the inherited worker stderr above the restart line.
- The C seed mirrors format, exit code, toggle, hook, and
  statements; f-string messages are frontend-only.
- Non-panic path: no added checks or stores; panic-free
  programs emit no panic runtime or tables.

```Nox
assert(1<2, "arithmetic still works");
print("alive");
```
```output
alive
```
