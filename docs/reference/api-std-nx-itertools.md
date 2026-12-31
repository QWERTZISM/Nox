# `std/nx/itertools.nx`

Import: `import "std/nx/itertools.nx";` (or the `std:` form where documented in STDLIB.md/NUI.md/WEB.md).

Declarations: 16 top-level, 0 methods.

- `function itertools_count` — `function itertools_count(start:long long,step:long long,take:long long):Vector<long long> {`
- `function itertools_repeat` — `function itertools_repeat(value:long long,take:long long):Vector<long long> {`
- `function itertools_cycle` — `function itertools_cycle(items:Vector<long long>,take:long long):Vector<long long> {`
- `function itertools_chain` — `function itertools_chain(a:Vector<long long>,b:Vector<long long>):Vector<long long> {`
- `function itertools_islice` — `function itertools_islice(items:Vector<long long>,start:long long,stop:long long,step:long long):Vector<long long> {`
- `function itertools_accumulate` — `function itertools_accumulate(items:Vector<long long>):Vector<long long> {`
- `function itertools_pairwise` — `function itertools_pairwise(items:Vector<long long>):Vector<Vector<long long>> {`
- `function itertools_zip` — `function itertools_zip(a:Vector<long long>,b:Vector<long long>):Vector<Vector<long long>> {`
- `function itertools_enumerate` — `function itertools_enumerate(items:Vector<string>,start:long long):Vector<Vector<String>> {`
- `function itertools_product` — `function itertools_product(a:Vector<long long>,b:Vector<long long>):Vector<Vector<long long>> {`
- `function itertools_combinations` — `function itertools_combinations(items:Vector<long long>,r:long long):Vector<Vector<long long>> {`
- `function itertools_permutations` — `function itertools_permutations(items:Vector<long long>,r:long long):Vector<Vector<long long>> {`
- `function itertools_takewhile` — `function itertools_takewhile(items:Vector<long long>,pred:PyIntPredicate):Vector<long long> {`
- `function itertools_dropwhile` — `function itertools_dropwhile(items:Vector<long long>,pred:PyIntPredicate):Vector<long long> {`
- `function itertools_groupby_sorted` — `function itertools_groupby_sorted(items:Vector<long long>):Vector<Vector<long long>> {`
- `function itertools_compress` — `function itertools_compress(data:Vector<string>,selectors:Vector<long long>):Vector<string> {`
