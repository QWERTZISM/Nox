# Types, ownership, borrow, move, exposure

C scalar names, fixed-width ints, float/double, bool, string (C view) vs owned String, arrays, Vector<T>, HashMap, Option/Result, move-only collections. No implicit conversions; checked casts trap. One owner per resource; lexical borrow blocks; move transfers; raw-address exposure blocks later borrow/move/drop (loop case P0.1); cleanup exactly once, defer LIFO snapshot then destructors reverse. See SEMANTICS S2/S6/S7.

```Nox
struct Point {x:int; y:int;}
let frame=Point(2,3);
borrow_mut frame as edit {edit.x=edit.x+40;}
let saved=move frame;
borrow saved as view {print(view.x);}
```
```output
42
```

Formal model (0.102): the rules above are formalized in `formal/` (SMT-LIB, z3-checked theorems: no use-after-move, no aliasing mutable borrow, cleanup exactly once, borrow escape impossible, Send/Sync derivation) with generated-program conformance in `tests/formal_ownership.py`. Verified model, not a compiler proof — see FORMAL.md / formal/README.md.
