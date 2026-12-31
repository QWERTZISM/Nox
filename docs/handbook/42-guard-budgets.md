# Guard budgets

## The problem

Deterministic resource guards keep dense input from ending
in an OOM kill or a hang, but caps set for an earlier,
smaller compiler reject legitimate large programs: 1 MiB
combined source, 64 modules, 524,288 indexing tokens,
2,048 bindings per body, 8,192 enums/interfaces.

## Why this feature exists

0.107 raises every guard budget x4 (combined source 4 MiB,
256 modules, 2,097,152 indexing tokens, 16,777,216 scanned
tokens, 8,192 bindings per body, 32,768 enums/interfaces,
65,536 callbacks; C seed token/AST/binding limit and source
cap likewise) and widens the declaration-table hash buckets
x4, because prepend copies the bucket string into the
monotonic arena and retained memory is quadratic in entries
per bucket. Dense proof (`tests/guard_budgets.py`): 3,000
bindings in one function, 9,000 enums, 100 modules, and a
>1 MiB / >524k-token source compile and run; adversarial
inputs past the new caps reject with a located diagnostic
naming the budget, in seconds, bounded RSS.

Honest limit: memory on function-dense input remains
superlinear (per-body binding-table copies); an 8,000
small-function source can still exhaust memory inside the
budgets. That predates 0.107 and is the next scaling debt,
not a semantics change. Budgets are implementation limits
(SEMANTICS S8.2), not language semantics.

## What breaks without it

Large legitimate programs hit caps sized for a smaller
compiler, and splitting across modules does not help
because the token and source budgets count the combined
load.

## Example

```Nox
let total=0;
for i in range(0,3000) {total=total+i;}
print(total);
```

This prints 4498500. The dense gate builds the same sum
from 3,000 named bindings in one function, past the old
2,048 binding budget.

## Exercise

Generate 9,000 enum declarations and build them; then
generate 40,000 and read the located budget diagnostic.

## Common mistake

Treating a budget rejection as a language error: the
diagnostic names an implementation limit and the remedy
(split the function/module), not invalid Nox.
