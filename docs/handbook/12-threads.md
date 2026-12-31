# Threads

## The problem
A server must do many things at once.

## Why this feature exists
Threads run work in parallel; mutex/atomics protect shared state; strict-threads rejects raw statics.

## What breaks without it
One thread means one slow request blocks everyone.

![diagram](../assets/12-threads.svg)

## Try it
```Nox
let total:long long=0;
for i in range(0,4) {total=total+10;}
print(total);
```
```output
40
```

## Exercise
Print 4*10 as the expected parallel total.

<details><summary>Solution</summary>

```Nox
print(4*10);
```
```output
40
```
</details>

## Common mistake
Shared mutable state without a mutex is a data race; use --strict-threads.

```nix-bad
let x:int=0; // shared raw static in threads
```
Compiler says (exact wording may include file/line): `rejected under --strict-threads (shape)`

Next: see [handbook index](index.md).
