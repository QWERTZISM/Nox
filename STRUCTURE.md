<!-- SPDX-License-Identifier: MIT -->
# Repository structure
This document describes the original full development tree. The public self-hosted distribution excludes the C seed directory (`src/`) and historical audit records (`evidence/`). See BUILDING.md for public build instructions.


This file is the layout contract for the tree. It documents where
code, documentation, tests and evidence live, how files are named,
which files are generated, and which files are build artifacts that
must never be treated as source. `tests/structure.py` machine-checks
the load-bearing parts of this contract (documented top-level
directories, the standard-library module count against the generated
API reference, the root `.nx` entry-point list, the 1,200-line source
cap, and source-file naming).

Counts below are the audited snapshot of 2026-12-29 (see
`evidence/standardize-structure.md` for the audit method and raw
numbers). Counts that are expected to move as the tree grows are
labelled as snapshot counts; the invariants in the last section are
the parts that must not drift silently.

## Layout

| Path | Contents | Snapshot |
| --- | --- | --- |
| `bootstrap/` | Nox frontend and driver written in Nox (`frontend*.nx` layers, `lexer.nx`, `parser.nx`, `driver.nx`, `commands.nx`, bridge shims) plus the C bridge (`bridge.c`, `libc_link.c/.h`, `tiny_backend.inc`). This is the self-hosting compiler front end. | 33 `.nx`, 2 `.c`, 1 `.h`, 2 `.inc` (+ 7 `.o` artifacts) |
| `src/` | C seed compiler: `nix.c` and `backend.c` with 27 headers (`emit*.h`, `types.h`, `ownership.h`, …). The trusted seed that builds the first stage; kept in lockstep with `bootstrap/` semantics where the seed subset applies (see `SEMANTICS.md`). | 2 `.c`, 27 `.h` |
| `std/` | Standard library, top level. One module per file. | 163 `.nx` |
| `std/nx/` | Python-named standard-library modules (`nx` namespace). | 94 `.nx` |
| `std/web/` | Web stack modules (HTTP/2 layers, server, …). | 21 `.nx` |
| `std/nui/` | Nui UI library modules (layered; see `NUI.md`, `STYLE.md`). | 28 `.nx` |
| `std/*.c`, `std/*.h`, `std/host/`, `std/nx_host/` | Native host runtime in C (`host.c`, `nx_host.c`, `threads.c`, `audit.c`, `wasm_runtime.c`, `allocator.h`) and its `.inc` fragments. | 5 `.c`, 1 `.h`, 20 `.inc` |
| `tools/` | Developer tools in Python: generators (`gen_*.py`), `nix_tool.py` (fmt/lint/doc/LSP entry), safety/profile/bench tooling, `tooling/` package, `c2nix_pkg/` package. | 71 `.py` (+ 2 `.c`) |
| `tests/` | Test suites, one Python file per suite, plus fixtures (`bench/`, corpora, `.nx`/`.c` inputs). | 186 `.py`, 334 files total |
| `examples/` | Runnable examples; top-level single-file demos plus package/module/ecosystem example projects in subdirectories. | 139 files, 78 top-level `.nx` |
| `formal/` | Formal models: 10 `.smt2` files at top level, `rocq/` with 12 Rocq theories (`.v`), differential harness and assurance docs. | 124 files |
| `docs/` | User/developer documentation in lowercase Markdown: `handbook/`, `developer/`, `reference/` (generated API pages, see below), `assets/`. | 476 files, 456 `.md` |
| `website/` | Static website (`index.html`, `tutorial.html`, `assets/`). | 11 files |
| `projects/` | Standalone sample/application projects, one directory each (36 projects: `nui-*`, `nx-*`, `profile-*`, `nix-driver`, `nix-kernel`, …). Each carries its own `nix.toml`/lock where applicable. | 203 files |
| `embedded/` | Embedded targets and demos (`avr/`, `cortexm/`, `msp430/`, `cmp/`, HAL and firmware `.nx`). | 24 files |
| `baremetal/` | Bare-metal boot code: `kernel.nx`, per-target `boot-*.nx`, `start*.S`, linker scripts `image*.ld`. | 10 files |
| `libc/` | C library headers, CRT objects sources, ABI lists (`abilists/`), `include/`, `crt/`; `libc/cache/` is generated stub libraries (artifact, see below). | 262 files |
| `editors/vscode/` | VS Code extension manifest, language configuration and TextMate grammar. | 4 files |
| `assets/` | Brand assets (logo SVG/PNG, favicons, app icons). | 11 files |
| `evidence/` | Per-tranche verification evidence: dated `*-itemN-YYYYMMDD.md` reports, older `*.txt` gate logs, `benchmarks.json` / `status.json`. Evidence is a record, not documentation; do not edit past reports to match later state. | 105 files |
| `.github/` | Prepared CI workflows and Dependabot config (not yet run against a public repository; see `CONTRIBUTING.md`). | 3 files |
| Root `*.md` | Normative and project-level documents (see naming below). | 40 files before this file |
| Root `*.nx` | Documented entry points and demos only; the exact list is pinned in `tests/structure.py` (16 files: `compiler.nx`, `nxir.nx`, `project_*.nx` ×6, `*_demo.nx` ×6, `atomic_workers.nx`, `freestanding.nx`). No new root `.nx` file without updating that list and this file in the same change. | 16 files |
| Root `nx`, `release.py`, `Makefile`, `install.ps1` | Launcher (Python, source), deterministic release-archive builder, build/test driver, Windows installer script. | — |
| Root `LICENSE`, `LICENSE-RUNTIME-EXCEPTION`, `NOTICE`, `PROVENANCE.json`, `SBOM.spdx.json`, `RELEASE-MANIFEST.json` | Licensing and release metadata. `RELEASE-MANIFEST.json` is regenerated by `release.py` and excluded from its own archive. | — |

Standard library total: **306 modules** = 163 (`std/`) + 94
(`std/nx/`) + 21 (`std/web/`) + 28 (`std/nui/`). The generated API
reference has exactly one `docs/reference/api-std-*.md` page per
module (306 pages), and `tests/structure.py` asserts the two counts
stay equal and the breakdown stays as documented. Adding or removing
a std module therefore requires regenerating the reference (below)
and updating the counts here in the same change.

## Naming conventions

- **Source files** (`.nx`, `.py`, `.c`, `.h`, `.inc`) are
  `snake_case`: `^[a-z][a-z0-9_]*\.(nx|py|c|h|inc)$`. This holds for
  all of `std/`, `bootstrap/` and `src/`, and for `tools/` and
  `tests/` with exactly these enumerated exceptions, pinned in
  `tests/structure.py`:
  - `tools/tooling/__init__.py`, `tools/c2nix_pkg/__init__.py`
    (Python package markers);
  - five hyphenated adversarial-corpus fixtures under
    `tests/adversarial_corpus/` (`borrow-mut-loop-view.nx`,
    `expose-one-arm-read.nx`, `p01-loop-exposure.nx`,
    `scoped-view-join.nx`, `shorten-one-arm.nx`).
  A new exception must be added to that list explicitly; do not
  rename an existing file just to satisfy the regex (see the
  stability rule below).
- **Root documents** are `UPPERCASE.md`, with `-` or `_` as the word
  separator as already established per file (`RELEASE-RC.md` vs
  `PROFILE_CATALOG.md`); `STABILITY-fa.md` is the one lowercase-suffix
  exception (language tag). New root documents follow the uppercase
  rule and are reserved for normative/project-level material.
- **`docs/` documents** are lowercase `kebab-case.md` or
  `snake_case.md` as already established in each subdirectory
  (`docs/reference/api-std-<module>.md` is generated; handbook and
  developer pages are lowercase). No uppercase Markdown under
  `docs/`.
- **Tests** are `tests/<area>.py`, `snake_case`, one suite per file,
  printing `<n> <area> checks passed`. Fixtures live beside the
  suite or in a named fixture subdirectory, never at the root.
- **Evidence** files are dated and item-scoped:
  `evidence/<topic>-item<N>-YYYYMMDD.md` for tranche reports (older
  `*.txt` gate logs predate the convention and are kept as-is).
  Evidence is append-only history.
- **Directories** are lowercase `snake_case` or single words
  (`std/nx_host/`, `docs/reference/`); project directories under
  `projects/` are `kebab-case` (`nui-hello`, `nx-grep`).

## Where new work goes

- New std module → `std/` (or `std/nx/`, `std/web/`, `std/nui/` by
  namespace), then regenerate `docs/reference/` and update the
  module counts here and in `tests/structure.py`.
- New compiler behaviour → `bootstrap/` (Nox frontend) and, where the
  seed subset covers it, `src/` (C seed) in the same tranche, with a
  regression fixture first (see `CONTRIBUTING.md`).
- New tool → `tools/<name>.py` (or the `tools/tooling/` package for
  fmt/lint/doc/LSP internals); generators are `tools/gen_<what>.py`.
- New test suite → `tests/<area>.py`; extend an existing suite when
  the area already has one.
- New example → `examples/` (single file) or
  `examples/<name>/` (project-shaped); new application →
  `projects/<kebab-name>/`.
- Documentation: normative language/project rules → root
  `UPPERCASE.md`; user/developer guides → `docs/handbook/` or
  `docs/developer/`; API pages are never hand-written (generated).
- Verification output for a tranche → `evidence/`, dated as above.

## Public import / API stability

A std module's path is its public import name, and a documented
declaration in `docs/reference/` is public API. **No module, file or
public declaration is renamed or moved without a compatibility
alias** (a facade module re-exporting the new location, or the old
name kept as a deprecated alias) and a `MIGRATION.md` entry in the
same tranche, per `COMPATIBILITY.md`. Internal split layers (e.g.
`std/web/http2_*.nx`, `bootstrap/frontend_*.nx`) are not public API,
but their names are still referenced by tests and docs, so the same
rule applies in practice: prove zero references before any rename,
otherwise keep the name. This standardization tranche made **no
renames**; the audit found no rename that was both needed and
zero-reference (see evidence file).

## Generated files — do not hand-edit

Regenerate with the named tool and commit the result:

- `docs/reference/api-std-*.md` (306 pages), `docs/reference/index.md`
  counts and `docs/reference/search-index.json`
  (schema `nix-search-index/1`) ← `tools/gen_reference.py`, run after
  any `std/` change.
- `API_CONTRACTS.md` ← `tools/gen_api_contracts.py` (from the search
  index and `PROFILE_CATALOG.md`).
- `std/unicode_tables.nx`, `std/unicode_collate_tables.nx` ←
  `tools/gen_unicode_tables.py`; `std/unicode_bidi_tables.nx` ←
  `tools/gen_unicode_bidi.py`; `std/regex_unicode_tables.nx` ←
  `tools/gen_regex_unicode_tables.py`; `std/nui/glyphs.nx` ←
  `tools/gen_nui_glyphs.py`.
- `RELEASE-MANIFEST.json` and `dist/Nox-Bootstrap-<version>.zip`
  (+ `.sha256` sidecar) ← `release.py`.

## Artifacts and caches — never source, never in the release zip

The working tree carries build products for local verification.
They are inventoried here, not deleted: several are the only local
proof of a past gate (cross-built drivers, the packaged archive),
so removal is an owner decision, not cleanup. `release.py` already
excludes all of them from the release archive
(`EXCLUDE_DIRS`/`EXCLUDE_FILES`/`EXCLUDE_SUFFIXES` there is the
authoritative list); nothing in this section may be added to a
source zip by hand.

- Root binaries: `nixc`, `nxc`, `nxc-hybrid`, `nxc-self`, `nxir`,
  `nx-imports`, `nx-native`, `nx-pkg`, `nx-registry`, `ir-object`
  (ELF executables; `nx` beside them is the Python launcher source,
  not a binary).
- `dist/` (packaged zip + sidecar), `dist-macos/` (30 files),
  `dist-windows/` (7 files): cross-build outputs.
- Object files: `bootstrap/*.o` (7), `std/*.o` (4), `libc/**/*.o`
  and `*.a`; suffixes `.o`, `.a`, `.elf` are zip-excluded.
- Caches: `.lia.cache`, `.nia.cache` (Rocq), `formal/rocq/**`
  `.vo`/`.vos`/`.vok`/`.glob`/`.aux`, `__pycache__/` directories,
  `libc/cache/` (generated stub libraries, rebuilt on demand),
  `.nix-build-config` (local build configuration).
- Scratch directories matching `tmp*`, `upgrade.*`, `recover.*`,
  `.probe`, `.wine-prefix` are zip-excluded by `release.py` and must
  not be committed as source.

There is no `.gitignore` in the tree today; if/when the tree is
pushed to a repository, the artifact list above is the starting
point for one (owner decision, not done here).

## Dead / duplicate inventory (audit snapshot)

From `evidence/standardize-structure.md` (2026-12-29), scanning
1,746 source files (`.nx/.py/.c/.h/.inc/.md/.toml/.json/.v/.smt2/
.sh/.S/.s/.ld/.js`, excluding binaries, caches, `dist*/`,
`libc/cache/` and `projects/*/build/`):

- **Exact duplicates: 8 groups, 16 files**, all intentional
  parallel fixtures, none safe to deduplicate without breaking the
  fixture that owns the copy: `examples/modules31` vs
  `examples/modules33` (`nix.toml`, `src/geo.nx`, `tests/smoke.nx`),
  `examples/packages30` vs `examples/packages32` (three `nix.toml`,
  `app/tests/arithmetic.nx`), and `baremetal/image-virt.ld` vs
  `projects/nix-kernel/kernel.ld`.
- **Empty source files: 0.**
- **Source files ≥ 1,200 lines: 0** (`.nx/.py/.c/.h/.inc`, enforced
  by `tests/structure.py`). Two Markdown files exceed 1,200 lines
  and are exempt by design: `README.md` (4,026) and `CHANGELOG.md`
  (1,712).
- No file was identified as dead with zero references proven across
  code, tests, docs and build files, so **nothing was renamed or
  deleted** in this tranche. Candidates for a future owner-approved
  cleanup are the root/`dist*` artifacts above (provenance-bearing,
  hence inventoried rather than removed).

## Invariants checked by `tests/structure.py`

1. No shipped source file (`.nx/.py/.c/.h/.inc`) reaches 1,200 lines.
2. The root `.nx` entry-point list is exactly the 16 documented
   files.
3. The documented split facades/layers exist.
4. `STRUCTURE.md` exists and every documented top-level directory
   exists.
5. Std module count is 306 (163 + 94 + 21 + 28) and equals the
   `docs/reference/api-std-*.md` page count.
6. Source-file naming in `std/`, `tools/` and `tests/` matches the
   `snake_case` regex, with only the enumerated exceptions above.
