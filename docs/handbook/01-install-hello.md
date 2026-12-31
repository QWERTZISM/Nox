# Install and hello

## The problem
You want the computer to do something and prove it ran.

## Why this feature exists
A compiler turns readable source into a native program; print shows the result.

## What breaks without it
Without a build step there is nothing to run; without output you cannot verify.

![diagram](../assets/01-install-hello.svg)

## Try it
```Nox
print("Hello, Nox");
print(40 + 2);
```
```output
Hello, Nox
42
```

## Exercise
Print your name and 6*7.

<details><summary>Solution</summary>

```Nox
print("Ada");
print(6 * 7);
```
```output
Ada
42
```
</details>

## Common mistake
Forgetting the semicolon.

```nix-bad
let x:int=1
print(x);
```
Compiler says (exact wording may include file/line): `error: expected ;`

Next: see [handbook index](index.md).
