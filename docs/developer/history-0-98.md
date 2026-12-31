# 0.98 — tooling (Go parity)

Why: 0.91–0.97 closed the Go backend surface a service runs
on and how it is verified; the remaining pillar is the tooling
around it — formatting, static checks, dependency fetching,
per-platform source selection, and cross-compilation.

How: entirely in the Python launcher layer, like `nx cover`
and the registry client before it; the compiler is unchanged,
so self-hosting and example IR parity carry over modulo the
version string. `tools/tooling/format.py` gains gofmt depth
(import sorting, case dedent, trailing-comment alignment,
`} else {` joining, ternary/operator spacing, block comments
in the lexer) behind gofmt flags (`-l/-d/-w/--check`, stdin,
directories, `./...`); idempotence and token preservation are
gated over the whole shipped corpus. `tools/tooling/vet.py`
is fourteen narrow token-stream analyzers behind `nx vet`
(`--checks`, `--json`). `tools/tooling/buildtags.py` parses
`//nix:build` expressions (plus legacy `// +build` and
GOOS/GOARCH filename suffixes) and the launcher filters staged
sources and test files per target + `--tags`, without touching
lockfiles or digests. `tools/proxy.py` serves a verified
registry mirror over the GOPROXY-shaped protocol
(`@v/list`, `.info`, `.mod`, `.zip`, `@latest`, sumdb lookup)
and the client implements `NXPROXY` fallback/`off`/`direct`
semantics with end-to-end checksum+signature verification and
a verified cache; `nx install --proxy` resolves through it.
`nx build --all-targets` cross-builds all seven targets
against the bundled libc stubs (0.88) with per-target
constraint re-evaluation and a hashed `build/dist/manifest.json`;
`--target X --exe` is the single-target executable form.

Design constraints: the formatter stays token-preserving
except import order, so formatting can never change semantics;
vet analyzers are deliberately narrow (false positives are
worse than misses) and do not re-run the type checker; the
proxy never serves or caches an unverified envelope, and a
tampered mirror entry is 404, not a warning; zero SDK means
no target sysroot/mingw/Apple SDK — host clang/ld.lld remains
the documented linker, and native Windows/macOS execution
smoke is still owed.

Proof: `tests/tooling_parity.py` — corpus fmt
idempotence/token preservation, fmt flags, every vet analyzer
positive + clean negative, build-tag expression/filename/
legacy/malformed cases, a tagged project built and tested,
all-targets cross-build under a scrubbed environment with
magic-byte and hash checks per target, and a loopback proxy
(list/latest/mod/download/sumdb, yanked and tampered
exclusion, fallback list, off/direct refusal, install-through-
proxy and run). Handbook ch34, TOOLING.md. Not stable/1.0.
