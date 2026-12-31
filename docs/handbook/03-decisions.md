# Decisions

## The problem
A program must react: pass or fail, open or closed.

## Why this feature exists
if/else chooses a path based on a true/false condition.

## What breaks without it
Without decisions every run does exactly the same thing.

![diagram](../assets/03-decisions.svg)

## Try it
```Nox
let score:int=42;
if score>=40 {print("pass");} else {print("retry");}
```
```output
pass
```

## Exercise
Print big if 100>50 else small.

<details><summary>Solution</summary>

```Nox
if 100>50 {print("big");} else {print("small");}
```
```output
big
```
</details>

## Common mistake
Parentheses around condition are not Nox style; braces are required.

```nix-bad
if true print(1);
```
Compiler says (exact wording may include file/line): `error: expected { (shape)`

Next: see [handbook index](index.md).
