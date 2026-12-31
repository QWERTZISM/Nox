# Files and JSON

## The problem
Programs must exchange data with the world.

## Why this feature exists
JSON is the common language of APIs; std/nx/json parses and writes it on String. (Renamed from std/py in 0.90; the old `std:py/` import spelling was removed in 0.96.)

## What breaks without it
Hand-rolled parsers break on escapes, unicode and nesting.

![diagram](../assets/11-files-json.svg)

## Try it
```Nox
import "std/nx/json.nx";
let r=json_loads("{\"a\": 41}");
let v=r.take();
let out=json_dumps(move v);
print(out.to_string());
```
```output
{"a": 41}
```

## Exercise
Round-trip [1,2,3].

<details><summary>Solution</summary>

```Nox
import "std/nx/json.nx";
let r=json_loads("[1, 2, 3]");
let v=r.take();
let out=json_dumps(move v);
print(out.to_string());
```
```output
[1, 2, 3]
```
</details>

## Common mistake
json_dumps consumes the value: pass move v.

```nix-bad
import "std/nx/json.nx";
let r=json_loads("{}");
let v=r.take();
let out=json_dumps(v);
```
Compiler says (exact wording may include file/line): `error: resource is move-only`

Next: see [handbook index](index.md).
