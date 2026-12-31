# Ownership internals

Binding table: id, name, scope, storage root, span, kind. States per binding/root: alive, borrowed (view/mut), moved, dropped, exposed. CFG joins merge predecessor states; conflicts diagnose both edges. Exposure persists across loop back edges; precise lifetimes end provably-dead views atomically. Interactive: ownership-visualizer.html.

```Nox
import "std/string.nx";
let s=String.from("state");
let t=move s;
print(t.length());
```
```output
5
```
