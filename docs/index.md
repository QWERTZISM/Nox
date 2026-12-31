# Nox documentation (0.122.0)

Nox is a statically typed, ahead-of-time compiled systems language:
C's machine model and layout, checked arithmetic, lexical ownership
with deterministic cleanup, no garbage collector, and no mandatory
object runtime. The compiler is written in Nox, bootstrapped from a
C17 seed, and uses an LLVM backend. Top-level statements run in
order; there is no required `main` function.

This is the official documentation set for the local
0.122.0 tree. It is **not stable/1.0** and not a Stable
release: the version is `0.122.0`, safety is not Rust-class
overall, native Windows and macOS execution are still owed, there
are zero external users, and there is no third-party module
ecosystem or public registry yet. The publish destination and the
security-reporting channel are github.com/QWERTZISM/Nox placeholders; no URL
or contact is invented in these pages.

## Official pages

- [Language reference](official/language-reference.md) — grammar
  summary, types, ownership, checked arithmetic, must-use
  `Result`, generics, classes, interfaces, patterns, inferred
  effects, derive, FFI/`unsafe`, threads, async, and Send/Sync,
  each with a short checked example or a labelled fragment.
- [Tooling](official/tooling.md) — every `nx` subcommand listed by
  `./nx --help`, the additional dispatched commands, and the
  `nxc-self` driver flags.
- [Targets](official/targets.md) — Linux, Windows, macOS, WASM,
  embedded, kernel/driver, GPU SPIR-V, and the safety profile,
  with the evidence level and honest limits of each.
- [Standard library](official/stdlib.md) — all 306 standard
  modules by group, linking to the generated API reference.
- [Formal verification](official/formal-verification.md) — the
  Rocq development (953 declarations, 953/953 assumptions closed),
  its tranches, trusted base, and clause traceability. This is
  not a verified-compiler claim.
- [Install and build](official/install-build.md) — building on
  Linux, cross-building the Windows compiler kit, and the macOS
  routes, verified against the tree.
- [Contributing](official/contributing.md) — style, structure,
  and the verification gates.
- [Changelog and release](official/changelog-release.md) — draft
  0.122.0 release notes, labelled unsigned with github.com/QWERTZISM/Nox
  destination and security channel.
- [Security](official/security.md) — reporting placeholder
  (github.com/QWERTZISM/Nox), supported versions, and the security model.

## AI agents, technical, verification

- [AI agent onboarding](ai/README.md) — self-contained guide for an
  agent unfamiliar with Nox: verified syntax, semantics, stdlib map,
  build/test commands, hallucinations to avoid. Root entry point:
  [../AGENTS.md](../AGENTS.md).
- [Technical documentation](technical/README.md) — compiler
  pipeline, runtime, stdlib, tooling, targets, formal architecture.
- [Verification report](verification/REPORT.md) — consolidated
  audit/formal/gate evidence with exact counts and trusted base.

## Reference, handbook, developer docs

- [Reference](reference/index.md) — grammar, semantics chapters,
  and the generated API page for every one of the 306
  `std/`, `std/nx/`, `std/web/`, and `std/nui/` modules, plus the
  searchable index (`reference/search-index.json`, schema
  `nix-search-index/1`). Regenerate with
  `python3 tools/gen_reference.py` after changing any `std/`
  module.
- [Grammar](reference/grammar.md) — the compact grammar summary.
- [Beginner handbook](handbook/index.md) — learn Nox by doing,
  chapter by chapter.
- [Developer handbook](developer/index.md) — how Nox was built,
  internals, and extension guides.
- [Tooling audit](tooling-audit.md) — the standalone
  `tools/tooling/audit.py` verification layer and its limits.

Normative and root documents (outside `docs/`, linked for
convenience): [LANGUAGE.md](../LANGUAGE.md) is the surface
reference, [SEMANTICS.md](../SEMANTICS.md) (S0–S9) is normative
where the two disagree, [BUILDING.md](../BUILDING.md) is the exact
build chain, [TOOLING.md](../TOOLING.md),
[STDLIB.md](../STDLIB.md), [CHANGELOG.md](../CHANGELOG.md),
[CONTRIBUTING.md](../CONTRIBUTING.md),
[SECURITY.md](../SECURITY.md), and
[SUPPORT.md](../SUPPORT.md).

## Current facts (item 28, local only)

- Version `0.122.0`, not Stable. Mission criteria: 40
  verified / 26 partial / 2 prior pass / 1 failed (N60, the
  security-reporting channel) / 2 insufficient, of 71
  (re-scored item 28-H).
- Rocq: 953 declarations (558 theorems + 261 lemmas + 130
  examples + 4 corollaries), 953/953 assumptions closed;
  traceability 68 clauses 7/37/12/9/3. Not a verified compiler:
  LLVM, the C seed/bridge, and the frontend outside the proved
  fragments remain trusted.
- Unsafe audit: 1,567 sites recounted item 28-G (900 blocks /
  42 impls / 625 externs). Channel type-confusion ×6 fixed;
  checkpoint longjmp ×2 contained/labelled, not class-c = 0.
- Gate: 163 unique suites; item 28-B 158/158 both LLVMs
  rerun-substituted (92,757/0/9 and 92,789/0/9 checks), C–G
  added 5 suites run in-tranche; no single clean 163 run claimed.
- WASM hello executed in headless Chrome 161 via the shim
  (stdout 42); demo rendering not browser-verified.
- Definition-cache cross-program reuse: 45/51 units reused for a
  second program over a sealed standard-library closure.
- Hello program: 6,120 B. Standard library: 306 modules.
- Windows: the compiler kit is cross-built and Wine-checked
  (`check`/`ir`); `build` additionally needs `libLLVM.dll`;
  native Windows execution is owed. macOS: Mach-O x86_64 and
  arm64 cross-built and unexecuted; native macOS is owed.
- Known limits stated plainly: payload enum variants are not
  implemented (`Option`/`Result` are the sum types), and LSP
  rename is scope-blind (textual analysis over the open
  document).

Every `Nox` code example in these docs is extracted, compiled,
and run by `tests/docs_examples.py` (check-only blocks are
labelled), and internal markdown links must resolve. Honest
status labels above are part of the documentation contract: a
target, gate, or execution path is claimed only at the level
actually run.
