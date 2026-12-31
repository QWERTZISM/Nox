# Threads, atomics, packages, tooling

Mutex/atomics with LLVM orderings, parallel_run joins, --strict-threads rejects raw statics. Packages: constraints (semver incl. prerelease rule), format-2 lock with content hashes and registry pins, vendored/offline, local registry with signed envelopes/yank/mirror (0.82, PACKAGES.md; no public registry/domain yet). Tooling: fmt/lint/LSP/doc (Python tools/nix_tool.py, labelled; LSP incremental sync/completion/hover/definition/references/rename/semantic tokens/workspace symbols/signature help, textual analysis), -g DWARF function+line+variable locations (params/locals/struct+closure-env composites), editors/vscode manifest+grammar (no JS client), reproducible release.py.

```Nox
print(4*10+2);
```
```output
42
```
