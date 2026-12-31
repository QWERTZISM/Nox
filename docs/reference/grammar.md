# Grammar

Programs: top-level statements, no required main. `let`/`const` name-before-type, semicolons, braces, no condition parentheses, `function name(a:int):int {}`, generics `<T>`, classes/interfaces/extends/implements, struct/enum/union, switch/match, for-in-range, while, defer, borrow/borrow_mut blocks, move, unsafe scoped, extern function, imports. Full surface in [LANGUAGE.md](../../LANGUAGE.md); normative rules SEMANTICS S0-S9.

```Nox
function add(a:int,b:int):int {return a+b;}
print(add(20,22));
```
```output
42
```
