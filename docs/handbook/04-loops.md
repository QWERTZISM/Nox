# Loops

## The problem
Adding numbers 1 to 5 by hand is fine; 1 to a million is not.

## Why this feature exists
Loops repeat work with a changing counter; range gives the sequence.

## What breaks without it
Copy-pasting a million lines is impossible and unfixable.

![diagram](../assets/04-loops.svg)

## Try it
```Nox
let total:long long=0;
for i in range(1,6) {total=total+i;}
print(total);
```
```output
15
```

## Exercise
Sum even numbers below 10 using a loop and if.

<details><summary>Solution</summary>

```Nox
let total:long long=0;
for i in range(0,10) {if i%2==0 {total=total+i;}}
print(total);
```
```output
20
```
</details>

## Common mistake
Off-by-one: range(1,6) stops before 6.

```nix-bad
for i in range(1,5) {print(i);}
```
Compiler says (exact wording may include file/line): `prints 1..4`

Next: see [handbook index](index.md).
