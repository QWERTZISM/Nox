# List and dict literals

## The problem

Building a small collection used to take a constructor plus
one `push` or `put` statement per element, and reading an
element meant `xs.at(i)` or unwrapping `m.get(k)`. Coming
from Python, `[1, 2, 3]`, `{"a": 1}` and `xs[0]` are the
spellings your fingers expect.

## Why this feature exists

Since 0.89 a list literal is a `Vector<T>` and a dict literal
is a `HashMap<K,V>` — the same collections, with the type
inferred from the first element (or from the annotation when
you write one). Indexing reads and writes them directly.
Nothing is dynamic underneath: the literal desugars to the
constructor plus one `push`/`put` per element, in order, and
emits the same code as the old form.

```Nox
import "std/vector.nx";
import "std/hashmap.nx";
let xs = [1, 2, 3];
xs[1] = 20;
print(xs[0] + xs[1] + xs[-1]);
let scores = {"red": 10, "blue": 42};
scores["red"] = 12;
print(scores["red"] + scores["blue"]);
print([10, 20, 30][2]);
```

```output
24
54
30
```

Rules that matter:

- Homogeneous: every element has the first element's type.
  `[1, "two"]` is a compile error naming both types. There
  are no implicit conversions, so `[1, 2.5]` also fails —
  annotate `Vector<double>` or write `[1.0, 2.5]`.
- Empty needs an annotation: `let xs:Vector<int> = [];`
  because `[]` alone has no element type to infer.
- Integer literals infer `long long`, like `let x = 1;`.
  Annotate for `Vector<int>`.
- Dict keys are integers or `string`; a duplicate key
  replaces the earlier value.
- Negative indices wrap from the end (`xs[-1]` is the last
  element); out of range and missing keys panic. `m.get(k)`
  still returns an `Option` when missing is normal.
- Ownership is unchanged: elements transfer in (`move x` for
  move-only values), and a temporary like `[1, 2, 3].length()`
  is destroyed exactly once after the use.

## What breaks without it

Nothing breaks — the old form still works and means the same
thing. Without literals you write the constructor and the
`push`/`put` statements yourself, and read with `at`/`get`.
Literals are sugar with a parity proof, not a new collection
type, so mixing both spellings in one program is fine.

## Exercise

Build a nested literal and read the inner value back out:

```Nox
import "std/vector.nx";
import "std/hashmap.nx";
let grid = {"row": [1, 2, 3]};
let opt = grid.take("row");
let row = opt.take();
print(row[2]);
```

```output
3
```

Solution: the dict value type is inferred as
`Vector<long long>` from the list literal. `take` transfers
the vector out (indexing `grid["row"]` would copy a move-only
value, which the compiler rejects), then `row[2]` reads it.

## Common mistake

Writing `let xs = [];` and expecting the compiler to guess.
It cannot: the error is `empty list literal requires a type
annotation, e.g. let xs:Vector<int> = [];`. The same shape
applies to `{}`. A second classic is `[1, 2.5]` — Python
promotes, Nox does not convert implicitly; write
`let xs:Vector<double> = [1, 2.5];` or start with a float,
`[1.0, 2.5]`, which makes later integer literals `double`.

## Honest limits

- No slicing (`xs[1:2]`), comprehensions, set literals or
  heterogeneous tuples.
- Indexing copies the element out, so move-only elements
  need `pop`/`remove`/`take`, exactly like `at`/`get`.
- Literals are frontend-only: the C seed compiler rejects
  them (SEMANTICS S6.13/S9), like the collections themselves.
