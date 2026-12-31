# Add a builtin — checklist

1 Fixtures first (good+bad+seed parity). 2 Frontend recognition + type/ownership rules. 3 IR emission. 4 Seed mirror or documented S9 frontend-only reject. 5 SEMANTICS/LANGUAGE update. 6 Parity vs previous version, selfhost, full make test exact counts. 7 Reserved-name check: text_byte/text_part/text_join/storage_remove/shift_remove/swap are taken.

```Nox
print(6*7);
```
```output
42
```

Concrete pointers (Phase 4 walkthrough): recognition and IR
emission for expression builtins are in
`bootstrap/frontend_expr.nx` (`primary_identifier` dispatch,
per-family `*_expr` functions); unary wrapping builtins have
two arity sites in `wrapping_expr`. Build with
`make nxc-hybrid nxc-self`, inspect IR with
`./nxc-self ir fixture.nx`, run targeted suites
(`tests/phase4_tooling.py`, `tests/tooling.py`,
`make selfhost-check`) before full `make test`. Full recipe
and rollback: CONTRIBUTING.md "Worked walkthrough".
