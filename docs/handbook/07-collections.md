# Collections

## The problem
One value is rarely enough: scores, users, prices.

## Why this feature exists
Arrays/Vector/HashMap store many values with checked indexing.

## What breaks without it
Separate variables per item cannot scale or be searched.

![diagram](../assets/07-collections.svg)

## Try it
```Nox
let scores:int[3]=[10,20,12];
let total:int=0;
for i in range(0,3) {total=total+scores[i];}
print(total);
```
```output
42
```

## Vector list methods (0.76)

`Vector<T>` speaks Python `list`: `append`, `extend`, `insert`,
`pop(index)`, `index`, `count`, `sort`, `reverse`, `clear`, `copy`.
Value removal is `remove_value` (returns bool) because
`remove(index)` already exists; `index` returns -1 when absent.

```Nox
import "std/vector.nx";
let v=Vector<long long>();
v.append(3); v.append(1); v.append(2);
v.sort();
print(v.at(0));
print(v.index(2));
print(v.pop());
print(v.length());
```
```output
1
1
3
2
```

## Exercise
Print the second item of [5,42,9].

<details><summary>Solution</summary>

```Nox
let v:int[3]=[5,42,9];
print(v[1]);
```
```output
42
```
</details>

## Common mistake
Index past the end panics at runtime (exit 101), it does not read garbage.

```nix-bad
let v:int[2]=[1,2];
print(v[5]);
```
At runtime it prints `panic: index out of bounds` with the source location and exits 101 (see [Panic UX](20-panic.md)).

Next: see [handbook index](index.md).
