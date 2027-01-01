<!-- SPDX-License-Identifier: MIT -->
# AGENTS.md — instructions for AI agents working on Nox

You are working on **Nox 0.122.2**, a typed compiled systems language.
The CLI is `nx`, source files are `.nx`, imports are `std:nx` / paths
like `import "std/vector.nx";`. Do not rename these. The language was
developed under the name NIX; only branding changed.

## Read first

1. [docs/ai/README.md](docs/ai/README.md) — self-contained onboarding:
   verified syntax, semantics rules, stdlib map, build/test commands,
   common hallucinations to avoid. If you were given only this file and
   that one, you can start developing.
2. [SEMANTICS.md](SEMANTICS.md) — normative behaviour.
3. [LANGUAGE.md](LANGUAGE.md) and
   [docs/official/language-reference.md](docs/official/language-reference.md).
4. [CONTRIBUTING.md](CONTRIBUTING.md) — gates and contribution rules,
   including the AI-agent section.
5. [docs/technical/README.md](docs/technical/README.md) — architecture.
6. [docs/verification/REPORT.md](docs/verification/REPORT.md) — audit,
   formal verification and gate evidence with exact counts.

## Non-negotiable rules

- Keyword is `function`. Top-level statements run in order; there is
  **no required `main`**, and `fn main()` is rejected. Never invent
  syntax: compile-verify every sample with `./nxc-self build` or label
  it unchecked.
- Checked arithmetic and bounds: overflow/out-of-bounds panic with
  exit 101. Wrapping only via explicit `wrapping_*`. No implicit
  conversions. `Result` is must-use; bind resource results directly.
- Ownership: `move`, `borrow … as view { }`, `borrow_mut … as edit { }`,
  deterministic cleanup, `defer <statement>;` (a statement, not a block).
- `unsafe`/`extern` only at explicit FFI/hardware boundaries, counted
  and audited. Safe code must never segfault.
- Generic x86-64/SSE2 default; wider SIMD only runtime-detected/opt-in.
- Never weaken a test, threshold or assertion to make a gate pass.
  Fix root cause, add a regression test, rerun the whole gate.
- Honest labels: local/merged/blocked/unverified, exact pass/fail/skip
  counts and hashes. Not Stable, not a verified compiler — LLVM, the
  C seed/bridge and runtime are trusted.
- Secrets transient only: never commit, print or store credentials.
- Licence is MIT (see [LICENSE](LICENSE)); new source files carry
  `SPDX-License-Identifier: MIT`. Third-party licences unchanged
  (see [NOTICE](NOTICE)).
- One coherent change per commit; push/merge/publish only on the
  owner's explicit approval for a named destination.

## Verify before claiming

```sh
./nxc-self --version          # Nox driver 0.122.2 (LLVM 19.1.1)
./nxc-self build hello.nx -o hello && ./hello
make selfhost-check           # stage2/stage3 byte-identical
python3 tests/structure.py    # layout guards
```

Full gate is `make test` (172 suites, 173 invocations); report exact counts.
