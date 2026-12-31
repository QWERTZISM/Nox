# Functions

## The problem
The same calculation is needed in many places.

## Why this feature exists
A function names a reusable recipe with inputs and a result.

## What breaks without it
Copy-pasted logic drifts: fix one copy, miss another.

![diagram](../assets/05-functions.svg)

## Try it
```Nox
function add(a:int,b:int):int {return a+b;}
print(add(20,22));
```
```output
42
```

## Exercise
Write square(n) and print square(9).

<details><summary>Solution</summary>

```Nox
function square(n:int):int {return n*n;}
print(square(9));
```
```output
81
```
</details>

## Common mistake
Forgetting return type/value.

```nix-bad
function f():int {print(1);}
```
Compiler says (exact wording may include file/line): `error: missing return (shape)`

Next: see [handbook index](index.md).
