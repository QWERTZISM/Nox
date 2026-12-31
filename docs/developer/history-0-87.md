# 0.87 — Website/docs/handbook

Tranche 3/3: documentation. No behavior or API change except
docs, website and version strings. Not stable/1.0.

- Reference regeneration now has an in-tree generator,
  `tools/gen_reference.py`: 140 modules, 1,708 declarations,
  1,581 public methods, 3,508 search entries. The previously
  committed reference had gone stale (index listed 25 String
  methods vs 78 on the page; std/sync.nx missing from the
  index; async declarations missing; HTTP/2 layer stubs dated
  the 0.85 split to 0.86). Regeneration is idempotent;
  `tests/docs_examples.py` still verifies coverage and runs
  every example.
- Beginner handbook: chapters 17-23 already covered closures,
  async, Send/Sync, panic, completeness, registry and
  debugger/editor; new chapter 24 covers performance numbers
  and the `--cpu` flag. Developer handbook: history pages for
  0.78 (missing), 0.85, 0.86 and this tranche.
- README and AGENT-HANDOFF were stale at 0.84; both now carry
  0.85/0.86/0.87. MIGRATION.md now covers 0.85-0.87 (no
  breaking changes). LANGUAGE.md, STDLIB.md, PACKAGES.md and
  docs/index.md version-current.
- Website: there was no website in the tree; `website/` now
  ships in-tree (index + tutorial + assets, zero external
  references) and mirrors the local publish package copy.
  Numbers updated to the honest 0.86 bench/gates with the
  cross-run caveat. Tutorial gained print/f-string and
  closure lessons (simulated client-side check, labelled).
  Desktop/mobile render screenshots remain owed: no browser
  tooling in the build VM; not faked.
- Gates: serial `make test` 10,119 PASS / 3 skipped, 0
  warnings, LLVM 19.1.1 (+24 vs 0.86: docs_examples and
  release SPDX checks for the new generator). Parity vs
  0.86 IR 0 diffs (68 example files); selfhost
  byte-identical; upgrade + recovery from 0.86 verified.
