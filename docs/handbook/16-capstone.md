# Capstone: score service core

## The problem
Combine everything: data, JSON, ownership, errors.

## Why this feature exists
A small core you could put behind the web API from chapter 14.

## What breaks without it
Pieces alone are exercises; combined they are a program.

![diagram](../assets/16-capstone.svg)

## Try it
```Nox
import "std/nx/json.nx";
function total(a:int,b:int,c:int):int {return a+b+c;}
let r=json_loads("{\"scores\": [10, 20, 12]}");
print(r.is_err());
print(total(10,20,12));
```
```output
false
42
```

## Exercise
Extend: print total(1,2,3).

<details><summary>Solution</summary>

```Nox
function total(a:int,b:int,c:int):int {return a+b+c;}
print(total(1,2,3));
```
```output
6
```
</details>

## Common mistake
Skipping error checks on parse.

```nix-bad
let v=json_loads("x").take();
```
Compiler says (exact wording may include file/line): `trap if error (shape)`

Next: see [handbook index](index.md).
