# Panic UX

## The problem

Your program crashes at 3 a.m. Before 0.80, a checked-operation
failure in Nox was a bare `llvm.trap`: the shell said
"Illegal instruction", exit 132, and nothing else — no reason,
no file, no line. You knew *that* it died, never *where*.

## Why this feature exists

Since 0.80 every checked failure is a **panic** with a stable
message: reason, source `file:line:col`, function name, an
optional fiber task line, and a symbolized backtrace. The
process exits with code **101**. The same path serves explicit
`panic`, `assert`, and `unreachable` statements, so a failure
you raise yourself reads exactly like one the compiler raises.

## What breaks without it

Without the message, an overflow in a price calculation and an
index bug in a parser look identical from the outside, and a
supervisor restarting a worker cannot log why it died. With
it, the first stderr line already names the failure class, and
the second line points at the statement.

## Syntax

```Nox
function withdraw(balance:int,amount:int):int {
    assert(amount>0, "amount must be positive");
    if amount>balance { panic(f"overdraft: {amount} > {balance}"); }
    return balance-amount;
}
print(withdraw(100,30));
assert(withdraw(100,30)==70);
print("ok");
```
```output
70
ok
```

`panic();`, `panic("msg");`, and `panic(f"...");` end the
program. `assert(cond);` and `assert(cond, msg);` panic only
when the condition is false, and the message expression is
evaluated only then. `unreachable();` marks code that must
never run. `panic` and `unreachable` are terminal like
`return`. Checked arithmetic needs no syntax at all:

```text
panic: arithmetic overflow
  at main.nx:2:5 in boom
stack backtrace:
  0: main (+0x15)
  1: <unknown> [0x...]
```

`NIX_BACKTRACE=0` hides the backtrace, `=full` shows up to 64
frames with addresses, and any other value (including unset)
shows up to 16 caller frames. There is no unwinding:
destructors and `defer` bodies do not run on panic, but stdout
is flushed first. Inside a fiber task the message gains a
`task: <id> (<name>)` line (name from `spawn_named`), and the
whole process still dies — isolation is by subprocess, and the
`std/web` supervisor restarts a panicked worker.

A program may define `nix_panic_handler` (exact signature in
LANGUAGE.md) to observe panics; freestanding, that hook is the
only reporting path and is expected to print and halt.

## Exercise

Write `function head(xs:Vector<long long>):long long` that
panics with an f-string message naming the length when the
vector is empty, and returns the first element otherwise.
Call it with a non-empty vector so the program succeeds.

Solution sketch: `assert(xs.length()>0, f"empty, length {xs.length()}");`
then `return xs.at(0);` — the message is only built when the
assertion actually fails.

## Common mistake

Expecting cleanup to run. A `defer print("bye");` before a
panic does **not** print: panic is process death with a
message, not an exception. If cleanup must happen, return a
`Result` instead of panicking. The other common mistake is
defining your own `panic` function — the name is reserved and
the compiler rejects it with `expected name`.


## When wrapping is what you mean

Checked arithmetic is the default because silent overflow corrupts
sizes, indexes, and money. Hashing and checksum algorithms are the
exception: there, modulo-2^width arithmetic is the specification.
Ask for it explicitly with `wrapping_add`, `wrapping_sub`,
`wrapping_mul`, `wrapping_neg`, `wrapping_div`, `wrapping_rem`,
`wrapping_shl`, and `wrapping_shr`. The result wraps at the operand
width instead of panicking; ordinary `+ - *` in the same program
still panic on overflow, so the wrapping sites stay visible in
review. Division by zero still panics even in `wrapping_div`.
