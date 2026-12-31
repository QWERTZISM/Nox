# Variables and types

## The problem
Programs must remember values: a score, a name, a price.

## Why this feature exists
A variable is a named box; its type says what fits and prevents mixing text with numbers.

## What breaks without it
Without types, "41"+1 is a runtime surprise instead of a compile error.

![diagram](../assets/02-variables-types.svg)

## Try it
```Nox
let score:int=41;
score=score+1;
const limit:int=100;
let ratio:double=1.5;
print(score);
print(limit);
print(ratio);
```
```output
42
100
1.5
```

## Exercise
Store width 6 and height 7, print area.

<details><summary>Solution</summary>

```Nox
let width:int=6;
let height:int=7;
print(width*height);
```
```output
42
```
</details>

## Common mistake
Putting text in an int box.

```nix-bad
let x:int="hi";
print(x);
```
Compiler says (exact wording may include file/line): `error: type mismatch, expected i32, got string`

Next: see [handbook index](index.md).
