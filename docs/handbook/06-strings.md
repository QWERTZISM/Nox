# Strings

## The problem
Text is data: names, messages, JSON.

## Why this feature exists
Owned String carries its length, so length and append are fast and safe; legacy string is a C view.

## What breaks without it
Length-less text made the old kernel 187x slower than C (fixed in 0.61).

![diagram](../assets/06-strings.svg)

## Try it
```Nox
import "std/string.nx";
let s=String.from("Nox");
s.append("!");
print(s.length());
print(s.to_string());
```
```output
4
Nox!
```

## Print and f-strings (0.76)

`print` takes any number of arguments, Python-style, and an
f-string interpolates expressions. A plain string never does.

```Nox
let age=30;
print("your age is", age, "old");
print(f"your age is {age}");
print("a", "b", sep="-", end="!\n");
let pi=3.14159;
print(f"pi={pi:.2f} {age:05d}");
print("plain {age} stays literal");
```
```output
your age is 30 old
your age is 30
a-b!
pi=3.14 00030
plain {age} stays literal
```

Owned `String` has the Python `str` methods (byte/ASCII semantics;
bind intermediates — chaining on a temporary is not supported):

```Nox
import "std/string.nx";
let s=String.from("  Hello, World  ");
let t=s.strip();
let u=t.upper();
print(u.to_string());
let csv=String.from("a,b,c");
let parts=csv.split(",");
print(parts.length());
let sep=String.from("-");
let joined=sep.join(move parts);
print(joined.to_string());
```
```output
HELLO, WORLD
3
a-b-c
```

## Exercise
Build "go" + "!" and print length.

<details><summary>Solution</summary>

```Nox
import "std/string.nx";
let s=String.from("go");
s.append("!");
print(s.length());
```
```output
3
```
</details>

## Common mistake
Using a String after moving it (see ownership chapter).

```nix-bad
import "std/string.nx";
let s=String.from("hi");
let t=move s;
print(s.length());
```
Compiler says (exact wording may include file/line): `error: use after move or lifetime end of s after move to t`

Next: see [handbook index](index.md).
