<!-- SPDX-License-Identifier: MIT -->
# Nox Bootstrap style guide

Adopted 0.66.0-dev, after the user asked whether software
engineering rules, design patterns, and clean code were being
followed. Honest answer then: process yes, structure mixed
(`std/nui/nui.nx` was 5,573 lines, `bootstrap/frontend.nx` was
5,668). Both splits are done: Nui in 0.66, frontend in 0.73
(eight layers, each <1,200 lines). `tests/nui.py` and
`tests/modules.py` machine-check the caps; lint L008/L009 warn
on file/function size in new code.

## File and function size

- Target: a file owns one responsibility and stays under
  ~1,200 lines. `std/nui/*.nx` modules are checked against this
  cap in `tests/nui.py` (`nui-module-size-*`).
- Target: a function fits on one screen (~60 lines). Longer
  functions extract a named helper (e.g. `span_rows` shared by
  trace viewer and network waterfall) instead of growing.
- One public entry point per module where possible
  (`std/nui/nui.nx` is a 34-line facade).

## Module layering (Nui pattern)

Nox has no mixins, traits, or partial classes, so Nui splits by
layered inheritance: each module declares one class extending
the previous layer (`NuiCore -> NuiBasics -> NuiOverlays ->
NuiInputs -> NuiNavigation -> NuiData -> NuiCharts -> NuiCode
-> NuiPlanning -> NuiChrome -> NuiConversation -> NuiDevtools
-> NuiCreative -> Nui`). Rules:

- Imports form a chain, never a cycle (checked:
  `nui-imports-acyclic`). A layer may only call methods from
  itself or earlier layers.
- `protected` members are the layer interface; `private` is for
  state no later layer may touch; `public` is user API.
- Adding a component means adding it to the layer that owns its
  responsibility, or a new layer at the end of the chain — never
  editing an earlier layer to depend on a later one.
- Every module header states its responsibility, its layer
  interface (`extends X`), and any labelled limitation.

The frontend split (0.73) uses the same idea without classes:
`frontend.nx` is a 20-line facade importing nine layers in
original source order — core (scanner/binding/CFG), types,
records, ownership, expr, closure (0.77), print (0.76), stmt, program. Layers import nothing;
combined-source globals are shared (diag.nx model); a layer may
use earlier layers only. Behavior proof: parity vs 0.72 on
83 examples+std files, 0 IR/diagnostic diffs; selfhost
byte-identical. The 0.75 refactor review cleared the remaining
L009 debt: `definition` (220 -> 111), `statement` (211 -> 73)
and `primary` (124 -> 89) extracted named helpers
(definition_*/statement_*/primary_number), parity vs 0.74
0 diffs, and the L009 allowlist is empty. `definition` is
reentrant (generic instantiation), so its helpers take explicit
values and return small structs — never new global state.

## Naming

- Types `PascalCase` (`NuiRect`, `String`, `Vector<T>`).
- Functions and variables `snake_case`; component methods are
  nouns or noun phrases (`trace_viewer`, `money_field`).
- Library free functions carry the module prefix (`nui_rgb`,
  `py_`/`re_` in `std/nx`), constants too (`nui_key_enter`).
- Booleans read as predicates (`hovered`, `submitted`, `is_err`).
- No abbreviations that need a glossary; `cfg`/`ir`/`abi` are
  domain terms and stay.

## Patterns used, and where

- **RAII / move semantics**: resources (`String`, `Vector`,
  canvas) are move-only values destroyed exactly once; cleanup
  is scope-bound, never manual `free`. Heap audit
  (`--audit-heap`, 0 live blocks) is the machine check.
- **Result/Option instead of exceptions**: fallible APIs return
  `Result<T,E>` / `Option<T>` (`std/nx` mirrors Python names but
  not its exceptions). Callers handle `is_err()` explicitly.
- **Immediate mode**: Nui components are functions called every
  frame; state lives in app variables, identity is derived from
  call order + label. No retained widget tree to desynchronize.
- **Table-driven data**: option lists, table rows, chart series,
  and span rows are newline/tab/comma-separated text parsed by
  shared helpers (`nui_split_options`, `nui_split_tab`,
  `nui_parse_values`) — one parser, many components.
- **State machines**: interaction is explicit states
  (idle/hover/active/focused, press+release click), springs are
  value+velocity+target, overlays are a deferred-draw queue.
- **Facade**: `nui.nx` re-exports the layer chain as one class;
  users import one path and never name a layer.
- **Deterministic rendering**: same input frames -> same pixel
  hash; hashes are regression tests, screenshots are reviewed
  visually before a milestone ships.

## Error and honesty rules

- Checked arithmetic traps; it never wraps silently. Casts that
  can fail trap. Out-of-range `substr`/index traps. Code that
  relies on a contract (trusted-length `text_*`) says so at the
  call site and in SEMANTICS.md.
- A component that cannot do the real thing says so in its
  header and in NUI.md (voice components draw UI, capture no
  audio; dropzone has no OS drag-and-drop). No fake capability.
- Skips in tests are explicit and never counted as passes.

## Comments

- Module header: responsibility, interface, limitations,
  license line.
- Function comment: what it returns and the state convention
  (who owns the value), not a restatement of the code.
- `TODO` without an owner/phase is not allowed; known debt is
  listed in the milestone report.

## Known exceptions (tracked, not hidden)

- Long protocol/component functions in `std/nx/`, `std/nui/`
  and `std/web/` (outside the lint corpus, which covers
  examples + std/*.nx + bootstrap/*.nx): state machines where
  extraction is churn without a bug or failing test; reviewed
  0.75 and left, listed in the tranche report.
- `std/nui/inputs.nx` (863) and `data.nx` (748) are the largest
  Nui layers; next split candidates if they grow past ~1,000.
- Some long component functions exceed the 60-line target where
  splitting would scatter one layout computation; they are the
  exception, reviewed at each phase.

## Structure (0.85)

- The 1,200-line cap now covers every shipped source file
  (`.nx`/`.py`/`.c`/`.h`/`.inc`), machine-checked by
  `tests/structure.py`; docs/markdown are exempt (README is a
  release-notes archive, split is a docs-tranche decision).
- Facade pattern: a split module keeps its public path as a
  facade importing/including layers in original source order
  (`std/web/http2.nx`, `tools/nix_tool.py`, `src/emit.h`,
  `std/nx_host.c`). C fragments (`.inc`, `emit_*.h`) are not
  standalone headers; each says so in its header.
- `H2Connection.respond/open_stream/collect/request` delegate
  to free functions in `http2_client.nx`; the method API is
  unchanged. New connection behavior goes in the layer that
  owns it, not the facade.
- Tree root holds entry points only. The demo programs and
  `project_*.nx` tooling sources stay at root by necessity,
  not sprawl: imports resolve inside the entry file's
  directory (module-root rule), so moving them under
  `examples/`/`bootstrap/` breaks their `std/` imports
  (verified 0.85; `std:` also resolves entry-relative).
  Python tooling lives in `tools/tooling/`, host-seam
  fragments in `std/nx_host/`.
- Embedded test programs are data modules
  (`tests/*_sources.py`); test logic stays in the test file.
