# 0.90 — std/py renamed to std/nx

The Python-inspired standard library moves from `std/py/` to
`std/nx/`, and its host seam from `std/py_host.c`/`std/py_host/`
to `std/nx_host.c`/`std/nx_host/`. Not stable/1.0.

## How it works

- Imports are `import "std:nx/json";` or the relative
  `import "std/nx/json.nx";`. Module and function names are
  unchanged (Python-inspired names, Nox semantics); only the
  directory and import prefix moved.
- Deprecated alias for one release: `module_path` in
  `bootstrap/frontend_program.nx` validates the spelling first
  (so `std:py//json` still rejects), then maps a `py/` prefix
  to `nx/` and warns once per importing file/spelling on
  stderr — stderr, not stdout, so `nxc-self ir` output stays
  clean. A relative path canonicalizing under `std/py/` gets
  the same treatment. The `nx` launcher's `validate_imports`
  mirrors the alias and warning for project builds.
- IR parity: the alias resolves to the same file, so old and
  new spellings emit identical IR, asserted in
  `tests/rename_nx.py` (14 checks: layout, new spelling silent,
  old/relative warn once, duplicate import warns once, invalid
  spelling rejected, IR identical).
- Internal sweep: imports, Makefile (`std/nx_host.o`), bridge
  flag (`nx_host`), test suites (`tests/stdlib_nx*.py`),
  reference pages regenerated as `api-std-nx-*.md`
  (`tools/gen_reference.py`), docs/handbook/website/locks use
  only the new names. Historical release notes and developer
  history pages keep the old paths, as written at the time.

## Evidence and limits

`tests/rename_nx.py` pins the alias behaviour. Full serial
gates 10,231 PASS / 3 skipped, LLVM 19.1.1 (+15 vs 0.89);
parity vs 0.89 on 55 examples 0 IR diffs; selfhost
byte-identical; upgrade+recovery from 0.89 verified. Limits: the alias is removed after 0.91 (extended in 0.91);
scripts naming `std/py_host.o` must update now (no alias for
the build object); the C seed still rejects these modules
entirely (SEMANTICS S9), alias included.
