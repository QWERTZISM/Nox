# Migrating from NIX to Nox (0.122.0)

**Short version: you do not need to change any code, commands, files, or
configuration.** With the first public release, **Nox 0.122.0**, the language
formerly presented as **NIX** is renamed to **Nox**. The rename is branding
only — the name used in prose, documentation, and release materials. Every
technical identifier stays exactly as it was.

## What changed

| Before | Now |
| --- | --- |
| Language name in prose/docs: NIX | Language name in prose/docs: **Nox** |
| Release identity | **Nox 0.122.0**, first public release |

That is the whole change. If you write about the language, say Nox. If you
build, run, or configure anything, nothing moves.

## What did not change

The following are intentionally kept as-is in 0.122.0, and existing projects,
scripts, and documentation that reference them keep working unchanged:

- **CLI:** the compiler/toolchain command remains **`nx`**. There is no
  `nox` command in this release; do not rename invocations in scripts, CI, or
  Makefiles.
- **Source files:** the file extension remains **`.nx`**. There is no `.nox`
  extension; do not rename source files.
- **Imports / standard library:** import paths remain **`std:nx`** (and the
  existing `nx`-based module naming generally). Do not rewrite imports.
- **Environment variables:** existing environment-variable names are
  unchanged. There is no new `NOX_*` environment namespace; keep setting the
  same variables you set before.
- **Language syntax and semantics:** unchanged by the rename. In particular,
  the function keyword is still `function`, top-level statements still run
  without a `main` function, and no source-level migration step exists.

## Compatibility aliases

Because the technical identifiers never changed, no compatibility aliases are
needed and none are introduced:

- `nx` is not an alias for a new command — it is simply still the command.
- `.nx` is not a legacy extension — it is still the extension.
- `std:nx` is not a legacy import prefix — it is still the import prefix.

Older material that says "NIX" and newer material that says "Nox" refer to
the same language; where old material shows `nx` commands, `.nx` files, or
`std:nx` imports, those examples remain correct as written. Only the prose
name is superseded.

## Checklist

1. Update prose, READMEs, and release references from NIX to **Nox** where
   convenient. This is cosmetic and can be done at any time.
2. Change nothing in code, build scripts, CI configuration, file names,
   imports, or environment variables.
3. If a tool, script, or document instructs you to use a `nox` CLI, `.nox`
   files, or `NOX_*` variables for 0.122.0, it is wrong for this release —
   keep using `nx`, `.nx`, and the existing environment names.
