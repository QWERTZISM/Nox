# Generics, classes, interfaces

Generic functions/classes with bounds, overload by arity, single inheritance + interfaces, visibility, static, override, constructors/destructors. No closures/async/reflection (documented limits).

```Nox
function twice<T>(value:T):T {return value+value;}
print(twice<int>(21));
```
```output
42
```
