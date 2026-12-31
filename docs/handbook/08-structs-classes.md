# Structs and classes

## The problem
A point is x and y together; a counter is state plus behaviour.

## Why this feature exists
Structs group data with C layout; classes add methods, privacy, interfaces.

## What breaks without it
Loose parallel variables lose meaning and invariants.

![diagram](../assets/08-structs-classes.svg)

## Try it
```Nox
struct Point {x:int; y:int;}
let p=Point(3,4);
print(p.x*p.x+p.y*p.y);
```
```output
25
```

## Exercise
Make a Rect struct 6 by 7, print area from fields.

<details><summary>Solution</summary>

```Nox
struct Rect {w:int; h:int;}
let r=Rect(6,7);
print(r.w*r.h);
```
```output
42
```
</details>

## Common mistake
Field order in constructor must match declaration.

```nix-bad
struct P {x:int; y:int;}
let p=P(1);
```
Compiler says (exact wording may include file/line): `error: arity (shape)`

Next: see [handbook index](index.md).
