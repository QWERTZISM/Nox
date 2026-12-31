# Pipeline walkthrough

source → lexer (bootstrap/lexer.nx) → parser → frontend.nx (binding identities, CFG, ownership states, type checking, IR emission) → bridge.c/backend.c (LLVM) → object/link. C seed src/ mirrors a subset for bootstrap/recovery; parity suites compare accept/reject and IR. Selfhost gate: stage2 object == stage3 object byte-identical.

```Nox
print("lexer parser frontend ir llvm");
```
```output
lexer parser frontend ir llvm
```
