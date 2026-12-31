# Closures

## The problem

A callback function cannot remember local state: a counter, a base
value, or a ticket it owns. Passing that state by hand through
every call is error-prone, and a raw function pointer cannot own
anything.

## Why this feature exists

Closures (0.77) package code with explicit captures. An inferred
literal is an inline environment value with a direct call and no
heap allocation; a named closure type erases different literals to
one fat value that can be stored, passed and returned, with
deterministic cleanup of what it captured.

## What breaks without it

Without closures, stateful callbacks need a hand-written struct
plus a function taking it everywhere, heterogeneous callbacks
cannot share one collection type, and ownership of captured
resources is a convention instead of a checked rule.

## Syntax

Captures are explicit and typed: `copy`, `move`, `borrow`,
`borrow_mut`, `rec`. Named types are `closure`, `closure mut`
(FnMut) and `closure once` (FnOnce, consumed by its call).

```Nox
closure Adder(x:int):int;
let base:int=40;
let f:Adder=closure [copy base:int] (x:int):int { return x+base; };
let n:int=0;
let inc=closure mut [copy n:int] ():int { n=n+1; return n; };
print(f(2));
print(inc());
print(inc());
```
```output
42
1
2
```

## Exercise

Write a `closure mut` counter starting at 10 that adds 5 per call,
call it twice, and predict the output before running it.

Solution: capture `copy n:int` with `n` starting at 10 and body
`n=n+5; return n;` prints 15 then 20.

## Common mistake

Forgetting a capture: using `base` in the body without listing it
is a compile error (undeclared captures must be listed in the
capture list). A `borrow` capture also cannot escape into a named
type, a return value or a collection; capture by `copy`/`move`
instead, or keep the closure local and `drop` it when done.
