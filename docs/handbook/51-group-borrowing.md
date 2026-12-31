# Group borrowing: churn invalidation, JSON diagnostics, noalias

## The problem

Exclusive borrowing rejects programs that are actually safe:
two mutable aliases to one buffer or record, where neither
alias destroys the storage the other points into. Rust
forbids this by uniqueness; Valen's group borrowing (the
inspiration here, read from source, not copied) allows
mutable aliasing and invalidates only references into child
groups that can be independently destroyed.

## What landed (0.117)

Inside a `borrow_mut` block the owner name is locked, but a
further `borrow`/`borrow_mut` of the owner now joins the
same alias group:

```Nox
let a:int[]=alloc(3);
borrow_mut a as v {
    borrow_mut a as w { w[0]=42; }
    print(v[0]);   // 42: mutation invalidates nothing
}
```

Churn stays forbidden while any alias is live: owner
drop/move, and a live slice (child-group view) at a
reborrow. `borrow_mut` cannot upgrade a shared borrow; a
shared group alias is const; aliases stay lexical and
cannot escape. No syntax change, no runtime cost,
frontend-only (the C seed rejects group joins, like
closures).

Two cheaper pieces landed first, as the spike plan ordered:
`--diag-json` renders diagnostics as one JSON object per
line for agents/editors (text stays default), and call-site
`noalias` is emitted only on fresh caller-allocated
sret/indirect ABI buffers, where it is proven by
construction. Broader noalias (receiver, string, slices)
was audited and rejected as unprovable in the current IR.

## Verification

`formal/group_borrow.smt2` machine-checks 8 theorems
(G1-G8: invariant, churn impossible under alias/slice,
alias write invalidates nothing, join requires an exclusive
group, no upgrade, reborrow blocked by live slice, cleanup
exactly once) — 69 z3 theorems total, verified model, not
a compiler proof. `tests/valen_group.py` covers accept/
reject, JSON diagnostics and noalias IR. Kill criteria:
examples parity (no accepted program may start rejecting)
and library differential rebuilds.

## Why this feature exists

Agents and humans both write the two-alias pattern; rejecting
it forces awkward restructuring or unsafe escapes. Group
borrowing accepts exactly the aliasing that cannot dangle.

## What breaks without it

Only convenience: pre-0.117 programs keep compiling unchanged
(examples parity 78/78). Without it, two mutable views need
index-based access or an unsafe block.

## Exercise

Write a buffer program with two mutable group aliases and a
live slice, and observe which reborrow the checker rejects.

## Common mistake

Trying to upgrade a shared borrow with `borrow_mut`, or
dropping the owner while a group alias is still live — both
are churn and stay rejected.
