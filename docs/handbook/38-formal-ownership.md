# Formal ownership: the verified model

## The problem

Ownership rules are easy to state and hard to be sure about:
can a moved value still be used on some path? Can a mutable
borrow ever alias? Does cleanup run exactly once on *every*
exit path, including move, closure capture and fiber spawn?
## Why this feature exists

Nox is developed for the age of AI: mistakes should be caught
at compile time, and confidence should rest on machine
checking, not on who wrote the code. So the ownership core —
binding states, borrows, captures, defer/destructor cleanup,
fiber escape, Send/Sync derivation — is written down as a
formal model in SMT-LIB (`formal/`) and its safety theorems
are checked by z3: no use-after-move, no aliasing mutable
borrow, cleanup exactly once, borrow escape impossible,
spawn requires Send. Generated programs then check that the
real compiler agrees with the model, verdict for verdict.
## What breaks without it

Without the model, each rule is only as trustworthy as the
test cases someone remembered to write. With it, the rules
themselves are proven consistent and safe for every operation
sequence — and the honest limit is stated in formal/README.md:
this verifies the *model*, and samples compiler agreement; it
is not a proof of the whole compiler.

```Nox
class Ticket {
    public let id:int;
    public constructor(i:int) { self.id=i; }
    destructor() { print("D", self.id); }
    public const function read():int { return self.id; }
}
function f():void {
    let a=Ticket(1);
    let b=Ticket(2);
    defer print(8);
    defer print(9);
    borrow a as view { print(view.read()); }
    print(0);
}
f();
```

```output
1
0
9
8
D 2
D 1
```

Defers run LIFO, then destructors newest-first, each exactly
once — theorem T8/T5 of the model, observed here at runtime.
Run the proof yourself: `pip install --user z3-solver`, then
`python3 tools/formal_check.py`.

## Exercise

Weaken one guard in `formal/ownership.smt2` — for example,
remove `(= shared 0)` from the BorrowMutBegin transition —
and run `python3 tools/formal_check.py`. Which theorems turn
`sat`, and what aliasing program does the counterexample
describe? Restore the file afterwards.

## Common mistake

Quoting this as "the compiler is verified". The theorems are
about the model in `formal/`; the conformance suite samples
compiler agreement on generated programs. Branch joins,
generics, collections, `unsafe` and codegen are outside the
model, and `unsafe impl Send/Sync` is still trusted.
