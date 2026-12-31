# Result and errors

## The problem
Files missing and bad JSON are normal, not crashes.

## Why this feature exists
Result<T,E> makes failure a value you must handle; no exceptions, no null.

## What breaks without it
Ignored error codes and null dereferences are how servers die.

![diagram](../assets/10-result-errors.svg)

## Try it
```Nox
import "std/nx/json.nx";
let r=json_loads("not json");
print(r.is_err());
```
```output
true
```

## Exercise
Parse {"a":1} and print is_err is false.

<details><summary>Solution</summary>

```Nox
import "std/nx/json.nx";
let r=json_loads("{\"a\": 1}");
print(r.is_err());
```
```output
false
```
</details>

## Common mistake
Unwrapping an error traps; check is_err first.

```nix-bad
import "std/nx/json.nx";
let r=json_loads("x");
let v=r.take();
```
Compiler says (exact wording may include file/line): `trap if error (shape)`

Next: see [handbook index](index.md).
