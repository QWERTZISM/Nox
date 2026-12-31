# Ownership, borrow, move

## The problem
Who frees memory, and when? C leaves this to hope.

## Why this feature exists
Every resource has one owner; borrow blocks lend it visibly; move transfers it; cleanup is exactly once.

## What breaks without it
Without ownership: leaks, double-free, use-after-free — the classic C bugs.

![diagram](../assets/09-ownership.svg)

## Try it
```Nox
import "std/string.nx";
let s=String.from("owned");
let t=move s;
print(t.length());
```
```output
5
```

## Exercise
Move a String and print the new owner length.

<details><summary>Solution</summary>

```Nox
import "std/string.nx";
let a=String.from("abcd");
let b=move a;
print(b.length());
```
```output
4
```
</details>

## Common mistake
Use after move is rejected with both sites named.

```nix-bad
import "std/string.nx";
let s=String.from("hi");
let t=move s;
print(s.length());
```
Compiler says (exact wording may include file/line): `error: use after move or lifetime end of s after move to t`

Next: see [handbook index](index.md).
