# `std/nx/functools.nx`

Import: `import "std/nx/functools.nx";` (or the `std:` form where documented in STDLIB.md/NUI.md/WEB.md).

Declarations: 4 top-level, 3 methods.

- `function functools_reduce` — `function functools_reduce(items:Vector<long long>,op:PyIntReducer):Result<long long,int> {`
- `function functools_reduce_init` — `function functools_reduce_init(items:Vector<long long>,op:PyIntReducer,init:long long):long long {`
- `function functools_sort_cmp` — `function functools_sort_cmp(items:Vector<long long>,cmp:PyIntComparator):Vector<long long> {`
- `class PyLruCache` — `class PyLruCache<V> {`

## Methods

- `get(key:string):Option<V>`
- `put(key:string,value:V):void`
- `length():long long`
