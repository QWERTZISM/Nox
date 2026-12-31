# Nox 0.122.0

For the standard library and Nui, choose a **nox-** platform archive from [compiler kits](https://github.com/QWERTZISM/Nox/releases/tag/v0.122.0-kit.1). See [KIT.md](KIT.md) for prerequisites. The standalone Linux binary is for bootstrapping.

Build on Linux x86-64 with the pinned self-hosted compiler using [GITHUB.md](GITHUB.md). The C seed is distributed separately.

```bash
gh release download "$(cat bootstrap.tag)" -R QWERTZISM/Nox -p nxc-linux-x86_64
bash tools/bootstrap-ci.sh ./nxc-linux-x86_64
```


<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="assets/nox-logo-white.svg">
    <img src="assets/nox-logo-black.svg" alt="Nox logo" width="160">
  </picture>
</p>

<h1 align="center">Nox</h1>

<p align="center">
  <strong>A typed, compiled systems language with Python-like readability,
  checked safety in safe code, and native-code performance.</strong>
</p>

<p align="center">
  Self-hosted · 306-module standard library · development snapshot
</p>

<p align="center">
  <strong>Version 0.122.0 — repaired development snapshot. Not Stable, not 1.0.</strong><br>
  Explicitly unsigned, with SHA-256 sidecars. Renamed from its development
  name NIX; the <code>nx</code> CLI, <code>.nx</code> files and
  <code>std:nx</code> imports are unchanged.
</p>

<!-- Badges: add real CI/release badges only after the first public CI run
     exists. No placeholder badge URLs are shipped. -->

---

## What is Nox?

Nox aims at the space between Python's readability and C's control.
Programs start with top-level statements — no required `main` — while
functions are declared with explicit types:

- `function` declarations, generics, classes, interfaces, closures
- ownership and borrow checking, deterministic cleanup
- checked arithmetic and bounds: overflow and out-of-bounds access panic
  definedly instead of wrapping or reading garbage
- `Option<T>` instead of null, must-use `Result<T, E>` instead of exceptions
- no implicit conversions; wrapping arithmetic only when requested
- explicit `unsafe` / `extern` boundaries for FFI and hardware access
- compile-time Send/Sync, async tasks, structured concurrency

Nox is written in Nox. A small C17 seed (`nixc`) bootstraps the Nox
frontend, which then compiles the full compiler into the self-hosted
driver `nxc-self`; stage-2 and stage-3 compiler objects are
byte-identical (`make selfhost-check`). Programs compile through LLVM
(19.1 or 17 preferred, 20.1 measured fallback) to small native
binaries — a hello-world executable is **6,120 bytes**.

Semantics are normative in [SEMANTICS.md](SEMANTICS.md); the surface
reference is [LANGUAGE.md](LANGUAGE.md) and the
[official language reference](docs/official/language-reference.md).

## A taste of the language

Compile-verified with the shipped driver; output shown is the actual output:

```nox
import "std/hashmap.nx";
import "std/outcome.nx";

function fib(n: long long): long long {
    if n < 2 { return n; }
    return fib(n - 1) + fib(n - 2);
}

let scores = HashMap<string, int>();
scores.put("blue", 42);
let blue = scores.get("blue");
print(blue.unwrap_or(-1));        // 42
print(fib(20));                   // 6765
let answer = Result<int, string>.ok(42);
print(answer.unwrap());           // 42
```

No null, no exceptions, no silent wrapping — and ignoring a `Result`
is a compile error.

## Verification status

This development snapshot includes [current checks](docs/verification/SNAPSHOT.md)
and [historical summaries](docs/verification/README.md). The following
figures are historical claims. The original raw reports were absent
from the supplied ZIP.

| Evidence | Result |
|---|---|
| Clean test gate, LLVM 19.1.1 | **169/169 suites, 93,907 checks pass / 0 fail / 16 skip** — single clean run, no rerun substitution |
| Clean test gate, LLVM 17.0.6 | **169/169 suites, 93,940 checks pass / 0 fail / 14 skip** — single clean run, no rerun substitution |
| Self-hosting | Stage-2/stage-3 compiler objects byte-identical on both LLVMs; hello binary exactly 6,120 B |
| Formal verification (Rocq/Coq 8.18) | **983/983 declarations closed** (583 theorems + 261 lemmas + 135 examples + 4 corollaries), 0 admitted, 0 axioms |
| Semantics traceability | 69 clauses: 7 proved-subset / 39 partial / 14 test-only / 9 trusted / **0 open** |
| Fuzzing | **1,000,000 inputs** on both frontends (2,000,000 checks), 0 crashes, 0 hangs |
| Differential testing | **100,000 programs** IR-compared + 5,000 × 2 executed on both frontends, **0 mismatches** |
| Reference model | 50,000 programs evaluated, 2,500 executed exact |
| Library audit | All **306 standard-library modules** audited and smoke-checked 306/306 |
| Unsafe/FFI audit | 1,567 sites inventoried (900 blocks / 42 impls / 625 externs); demonstrated safe-code holes fixed with regression tests |
| Security audit | Cloudflare security-audit skill, 477 files / 48 units; confirmed findings fixed, secrets scan 0 hits |
| Dependency scan (OSV) | 10 shipped runtime/system libraries: **0 known vulnerabilities** at the queried versions |
| Mission criteria (71) | 40 verified / 26 partial / 2 prior pass / 1 failed (security channel, pending GitHub private-reporting enablement) / 2 insufficient |

Honest boundary: this is verified models plus subset refinement and
translation validation — **not a fully verified compiler**. LLVM, the
C seed/bridge, the runtime, and the frontend outside the proved
fragments remain trusted, and the trusted base is enumerated in
[formal/rocq/TRUSTED_BASE.md](formal/rocq/TRUSTED_BASE.md) and
[FORMAL.md](FORMAL.md).

## Benchmarks

Historical measurements follow. The original benchmark log was unavailable.
Lower is faster; Nox runs with checked arithmetic and bounds **on**.

**Versus C, 42 programs, quiet host** (item 4,
original benchmark report unavailable):

| Metric | Result |
|---|---|
| Runtime geomean vs C | **0.9908× C** over 42 programs, checksums 42/42 |
| Binary size median | **14,384 B** |
| Hello-world binary | **6,120 B** |
| Compile time median | 0.189 s vs C 0.171 s (1.11×, session-labelled) |

**Six languages, 13 common kernels, 28 Dec 2026** — C, C++, Rust, Xu,
Blood and Nox, all 78 programs output-identical, interleaved
CPU-pinned medians, moderate contention labelled. Geomean runtime
versus C:

| Subset | C++ | Rust | **Nox** | Xu | Blood |
|---|---:|---:|---:|---:|---:|
| Compute 9 | 0.989 | 0.979 | **0.800** | 0.826 | 1.028 |
| All 13 | 1.427 | 1.258 | **0.915** | 1.191 | 0.902 |
| Excluding library-dominated sha256/search/sort | 1.038 | 1.111 | **0.830** | 0.925 | 1.018 |

On that session Nox had the smallest binary median (**10,288 B**,
vs C 16,168 B, Rust 4,497,816 B) and a cold compile median of
0.193 s vs C 0.180 s. Known gaps remain in substring search,
SHA-256 (OpenSSL/hardware paths are faster), sieve and some hash
shapes; library kernels measure standard-library choices as much as
language. C/C++/Rust/Xu ran unchecked or wrapping; Nox speed is with
checks on.

## Quickstart

The release package is source-only: no prebuilt compiler is shipped.
You need a C compiler, `make`, Python 3.11+ (for the `nx` launcher
and test gates), and LLVM 19.1 or 17 (20.1 is the measured fallback).
Full instructions: [BUILDING.md](BUILDING.md) and
[docs/official/install-build.md](docs/official/install-build.md).

```bash
# in the extracted source tree
make nxc-self std/host.o std/nx_host.o nx-tools
./nxc-self --version
# Nox driver 0.122.0 (LLVM 19.1.1)
```

Plain `make` builds `nxc-self` using the sibling seed.

```bash
printf 'print("hello from Nox");\n' > app.nx
./nxc-self build app.nx -o app && ./app
# hello from Nox

./nxc-self build collections_demo.nx -o demo && ./demo
# 42
# -1
# 42
# 42

make selfhost-check   # proves Nox builds Nox, byte-identical
```

## Build by platform

Summary only — [BUILDING.md](BUILDING.md) is the exact chain.

- **Linux x86-64 (verified host).** Install a C compiler, `make`,
  Python 3.11+, LLVM 19.1 or 17, and the host-service dev libraries
  listed in BUILDING.md, then run the quickstart build above.
  Native builds need no `clang`/`ld.lld`; cross-compiling does.
  libLLVM is required and **not bundled**.
- **Windows (kit cross-built, native run owed).** The compiler kit
  (`nxc-self.exe`, `nixc.exe`, runtime objects, `std/`, `libc/`,
  `nx` launcher + `nx.cmd` shim, `install.ps1`) is cross-built and
  verified under Wine for `--version`/`check`/`ir`. Compiling
  programs (`build`/`obj`) additionally needs a user-supplied
  `libLLVM.dll` (19.1, 17, or 20.1) beside `nxc-self.exe` or named
  by `NIX_LLVM_LIB`; no Windows libLLVM is bundled. Python 3.11+ is
  required for `nx`. **Native Windows execution is still owed**, and
  TLS/sqlite/compression/async seams return ENOSYS on Windows today.
- **macOS (cross-built, native run owed).** Mach-O drivers for both
  x86_64 and arm64 cross-compile from Linux (`make macos-driver`,
  unsigned, unexecuted). A native source build on a Mac (Xcode CLT +
  Homebrew LLVM, `NIX_LLVM_LIB` pointing at `libLLVM.dylib`) is
  documented in BUILDING.md but **has not yet been run on a real
  Mac**; signing and notarization are not claimed.

## Standard library

306 modules under `std/`, each with a generated API page. Highlights:

- **Core:** collections (`Vector`, `HashMap`, `Set`, B-tree, heap,
  slotmap, bitset), strings/Unicode, `Option`/`Result` combinators,
  lazy iterators, JSON/CSV/XML, encoding, compression seams.
- **Backend:** `std/web` HTTP server, routing, WebSocket, SSE, jobs
  queue, PostgreSQL/MySQL/SQLite clients, Redis-shaped client
  (fake-server proven; no Mongo/Cassandra/Dynamo claim).
- **Crypto:** pure-Nox RSA/ECDSA/X25519/Ed25519/X.509 in `std/nx/` —
  **not externally audited**, no FIPS claim ([CRYPTO.md](CRYPTO.md));
  TLS handshake crypto is the labelled OpenSSL seam.
- **UI:** Nui, a pure-Nox UI toolkit (~210 component kinds,
  responsive layout, Persian RTL), audited and tested with the rest
  of the library; native Windows/macOS loops and audio/video
  decoding remain gaps.
- **Systems:** async runtime, structured concurrency, property
  testing with shrinking/replay, derive helpers, inferred-effects
  checking, safety/real-time profile tooling.

Reference: [STDLIB.md](STDLIB.md) ·
[docs/official/stdlib.md](docs/official/stdlib.md)

## Tooling

- `nxc-self` — self-hosted compiler driver
  (`check|ast|tir|ir|cfg|build|obj|lib|asm`, `--diag-json`
  machine-readable diagnostics, `--targets`).
- `nx` — project launcher: build/run/test, incremental HMAC-sealed
  verdict and def-level compile caches (cross-program reuse 45/51
  units on the measured pair), test selection, package commands
  (local/loopback registry proof; no public registry exists yet).
- LSP server (stdio), formatter, gdb support, profiler, inferred
  effects (`nx effects`), derive expansion (`nx derive`),
  C-to-Nox transpiler (output labelled unsafe until cleaned),
  GPU SPIR-V generator (software correctness only).

Reference: [TOOLING.md](TOOLING.md) ·
[docs/official/tooling.md](docs/official/tooling.md)

## Targets

`./nxc-self --targets` lists `x86_64`, `aarch64`, `armv7`,
`riscv64`, `windows`, `macos`, `macos-arm64`, `wasm32`
(WASI preview1; hello verified in real headless Chrome, stdout 42 —
see [WASM.md](WASM.md)), and freestanding tiny-embedded targets
`avr`, `msp430`, `cortex-m` (emulator evidence only). A Linux
kernel-module proof runs under QEMU ([KERNEL.md](KERNEL.md)).

Evidence levels differ per target and are labelled: Linux x86-64 is
the verified host; Windows is Wine-checked; macOS is cross-linked
and unexecuted; embedded/GPU/kernel results are
emulator/software-renderer scoped. See
[docs/official/targets.md](docs/official/targets.md).

## Pros

- **Readable and typed.** Python-like top-level flow with explicit
  types, generics, classes and closures — no required `main`.
- **Safe by default.** Checked arithmetic/bounds, ownership and
  borrow checking, no null, must-use `Result`, Send/Sync checked at
  compile time; `unsafe`/`extern` are explicit and audited.
- **Fast with checks on.** 0.9908× C geomean over 42 programs;
  fastest compute geomean in the six-language session.
- **Small binaries.** Hello 6,120 B; 14,384 B median over the
  42-program corpus.
- **Batteries included.** 306 stdlib modules: web backend,
  databases, crypto, UI (Nui), async, testing, tooling.
- **Evidence-first.** Proof reports, audit records, fuzz and
  differential campaigns, and clean gates on two LLVM versions ship
  in the repository, not just in release marketing.
- **Self-hosted.** The compiler compiles itself byte-identically.

## Cons and limitations

Read these before adopting Nox for production work:

- **Pre-1.0, not Stable.** First public release; zero external users
  so far; 0.x minor bumps may break, with breaks recorded in
  [MIGRATION.md](MIGRATION.md) / [COMPATIBILITY.md](COMPATIBILITY.md).
- **Not a verified compiler.** Rocq proofs cover models and proved
  fragments; LLVM, the C seed/bridge, runtime and frontend outside
  those fragments are trusted.
- **Native Windows/macOS owed.** Windows is Wine-checked and needs
  a user-supplied `libLLVM.dll`; macOS drivers are cross-built and
  unexecuted. libLLVM is external on every platform, not bundled.
- **Language gaps.** Payload enums are not implemented (Option/Result
  are the sum types); LSP rename is scope-blind and cross-file
  rename is absent; DWARF column information is limited.
- **Compile-speed floor.** Warm one-line rebuilds are 2–4.7× faster
  than before the def-level cache, but the frontend re-lowering and
  Python launcher floor remain; whole-program compiler rebuild is
  ~17–18 s.
- **Performance gaps.** Substring search, SHA-256 vs OpenSSL,
  sieve and some hash shapes trail the best C/library paths;
  generic x86-64/SSE2 is the default target, wider SIMD is
  runtime-detected opt-in only.
- **Crypto not externally audited.** Pure-Nox public-key stack has
  no independent audit and no FIPS claim; OpenSSL remains the
  audited TLS path.
- **Ecosystem is young.** No public package registry yet, support is
  owner-only best-effort for the current minor, and the release is
  explicitly unsigned (verify the SHA-256 sidecars).

## Documentation

- [docs/index.md](docs/index.md) — documentation index
- [docs/official/language-reference.md](docs/official/language-reference.md) — language reference
- [docs/official/install-build.md](docs/official/install-build.md) — install and build
- [docs/official/stdlib.md](docs/official/stdlib.md) — standard library
- [docs/official/tooling.md](docs/official/tooling.md) — tooling
- [docs/official/targets.md](docs/official/targets.md) — targets
- [docs/official/formal-verification.md](docs/official/formal-verification.md) — formal verification
- [docs/verification/REPORT.md](docs/verification/REPORT.md) — audit, formal verification and verification report
- [docs/verification/README.md](docs/verification/README.md) — evidence index
- [AGENTS.md](AGENTS.md) + [docs/ai/README.md](docs/ai/README.md) — onboarding for AI agents new to Nox
- [docs/technical/README.md](docs/technical/README.md) — architecture and internals
- [website/index.html](website/index.html) — project website (static, in-tree)
- [STRUCTURE.md](STRUCTURE.md) — repository structure map
- [BUILDING.md](BUILDING.md) — exact build/install chain
- [LANGUAGE.md](LANGUAGE.md) — language surface reference
- [SEMANTICS.md](SEMANTICS.md) — normative semantics (S0–S9)
- [CHANGELOG.md](CHANGELOG.md) — per-version history
- [RELEASE-NOTES-0.122.0.md](RELEASE-NOTES-0.122.0.md) — this release
- [MIGRATION-NOX.md](MIGRATION-NOX.md) — NIX → Nox rename notes

See [CHANGELOG.md](CHANGELOG.md) and `docs/developer/history-*.md` for design history.
See [STRUCTURE.md](STRUCTURE.md) for the repository map.

## Contributing

Contributions go through GitHub issues and pull requests. Read
[CONTRIBUTING.md](CONTRIBUTING.md) first: fixtures first, honest
labels, local verification as the gate. AI agents: see the AI-agent rules in CONTRIBUTING.md and start from AGENTS.md. Participation is governed
by [CODE_OF_CONDUCT.md](CODE_OF_CONDUCT.md).

## Security

See [SECURITY.md](SECURITY.md). Private reporting is pending confirmation.
Use the private form only once available. Do not open a
public issue for an unfixed vulnerability. This release is
explicitly unsigned with SHA-256 sidecars — verify the sidecar,
and do not trust any copy claiming to be signed.

## Support

Owner-only, best-effort, current 0.x minor only — see
[SUPPORT.md](SUPPORT.md). Support goes through GitHub issues.

## License

MIT ([LICENSE](LICENSE)), copyright Qwert (zeroexlive). Use, modify,
and distribute Nox and programs you compile with it under the MIT
terms; keep the copyright and permission notice. Third-party
components keep their own licences — see [NOTICE](NOTICE).
