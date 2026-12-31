# 0.85 — Structure refactor/restyle

Tranche 1/3 after the state-of-the-art queue: structure.
Behavior-identical; no API or semantics change.

- Every shipped source file is under 1,200 lines,
  machine-checked by `tests/structure.py` (aggregated checks,
  stable count). Split behind existing public paths (facades):
  `std/web/http2.nx` 1,772 -> facade + http2_types /
  http2_connection / http2_frames / http2_client inheritance
  layers (passing `self` is move-only and a `borrow_mut` view
  copies, so free-function extraction lost mutation in a probe;
  the Nui layering pattern was used instead, public API
  unchanged, http2 IR differs from 0.84 by layer symbols);
  `tools/nix_tool.py` 1,982 -> facade/CLI + `tools/tooling/`
  package; `std/py_host.c` 4,480 and `src/emit.h` 1,322 ->
  fragments included in original order (preprocessed TU
  unchanged apart from line markers); `tests/test.py`,
  `tests/http2_grpc.py`, `tests/stdlib_py2.py` split with
  assertions unchanged.
- Root demos and `project_*.nx` stay at root: imports resolve
  inside the entry file's directory (module-root rule), so
  moving them breaks their `std/` imports — verified by driver
  error, documented in STYLE.md, guarded by the structure
  test's root-layout check.
- Dead code removed only with evidence. README (docs archive)
  is exempt from the size cap; splitting it is a docs decision.
  Not stable/1.0.
