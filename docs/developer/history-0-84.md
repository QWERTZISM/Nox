# 0.84 — Debugger/LSP depth

State-of-the-art queue item 8 (final): debugger/LSP depth.
Queue complete after this tranche; not stable/1.0.

- DWARF variables: frontend_core owns the debug type/variable
  registries (length-prefixed records, deduplicated type bodies);
  frontend_types builds DIType bodies from type tags and hooks
  `declare_slot_root`, so every named slot (parameter, local,
  for-loop, method/closure `self`) gets a `DILocalVariable` +
  `llvm.dbg.declare`. Records (struct/class/closure env) become
  `DICompositeType` with member offsets (natural layout; packed
  byte offsets; union offset 0), so closure captures and fiber
  closure locals are visible. `retainedNodes` per DISubprogram.
  Non-`-g` IR unchanged (parity gate). Borrow views/globals have
  no variable entry; aggregates may be `<optimized out>`.
- Proof: tests/tooling.py IR + readelf DW_TAG_formal_parameter/
  variable/member checks always; gdb session (break, print
  param/local, step) when gdb is present, explicit SKIP
  otherwise. Tranche-time gdb 15.1 obtained user-locally:
  `print a` = 40, step, `print s` = 41.
- LSP (tools/nix_tool.py): incremental UTF-16 sync, completion
  (keywords/decls/locals/members/snippets + resolve), hover
  (locals/params/fields/keywords), exact definition, references,
  rename/prepareRename, documentHighlight, exact diagnostic
  ranges, semantic tokens full+range, workspace symbols,
  hierarchical document symbols, range formatting, signature
  help. Textual analysis over the open document: no cross-file
  definition/references/rename.
- editors/vscode/: extension manifest, TextMate grammar,
  language configuration, README with generic LSP client configs.
  No bundled JS client (no vendored vscode-languageclient).
