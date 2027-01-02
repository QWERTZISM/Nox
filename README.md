<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="assets/nox-logo-white.svg">
    <img src="assets/nox-logo-black.svg" alt="Nox logo" width="160">
  </picture>
</p>

# Nox

**A self-hosted systems language for the age of AI.**

Nox aims to make code easy to review, whether a person or an AI agent
wrote it. Explicit types show what a function expects. Ownership checks
catch invalid uses of data. Checked arithmetic makes overflow visible.

[Download the 0.122.2 development kit](https://github.com/QWERTZISM/Nox/releases/tag/v0.122.2) · [Quickstart](#quickstart) · [Nox Zen](#nox-zen) · [Contribute](CONTRIBUTING.md)

Choose the platform archive beginning with **nox-** for the compiler,
306 standard library modules including Nui, and the installer.
See [KIT.md](KIT.md) for prerequisites.

## Nox Zen

- Write code a reader can explain.
- Preserve correct results before optimizing for speed.
- Make ownership, side effects and unsafe operations explicit.
- Fail visibly when a program cannot proceed safely.
- Keep the language small. Justify each new feature with a real use case.
- Prove what you can, test the implementation and state what remains uncertain.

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

The Nox compiler is written in Nox and uses LLVM to generate native code.
The [self-hosted build](GITHUB.md) starts from a pinned compiler release
and builds the current compiler from source.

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
from the public source snapshot.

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
native bridge, the runtime, and the frontend outside the proved
fragments remain trusted, and the trusted base is enumerated in
[formal/rocq/TRUSTED_BASE.md](formal/rocq/TRUSTED_BASE.md) and
[FORMAL.md](FORMAL.md).

## Development checks on main

A fresh `nx check` cache now identifies the compiler directly and avoids an
extra LLVM version probe. Fixed-size arrays carry debugger-visible bounds in
`-g` builds. The source-tree language server uses private temporary files for
unsaved text and rejects ambiguous renames and name collisions.

[CI checks](docs/PERFORMANCE.md#15-consolidation-checks) cover executable
size, paired runtime measurements, deterministic kit packaging, concurrent
builds and the [C ABI contract](COMPATIBILITY.md#c-abi-regression-gate).
The [proof inventory](formal/rocq/INVENTORY.md) tracks the current branch.
These changes will reach downloaded kits with a future release.

## Benchmarks

The [performance work log](docs/PERFORMANCE.md) includes reproducible workloads,
local measurements and proof limits. These changes preserve existing Nox syntax.

- [Incremental builds](docs/PERFORMANCE.md#13-incremental-builds-and-checked-specialization) reuse authenticated module interfaces and unchanged link results. Set `NIX_DEF_JOBS=1` for serial `nx build --separate`.
- Repeated generic calls reuse the last validated specialization. Unsigned multiplication by a small power of two uses a checked shift and preserves the overflow panic.
- Simple constant byte pushes into reserved vectors can use a bulk fill. Insufficient capacity retains the checked growth loop.
- The backend borrows the IR buffer and registers each LLVM target family once per process. Native Linux direct links use `posix_spawnp`.
- Modern Linux x86-64 deployments can opt into packed relocations with `NOX_PACK_RELOCS=1`. See [loader requirements](docs/PERFORMANCE.md#12-optional-packed-relative-relocations).
- The compiler skips an impossible overflow check for small signed 64-bit numerators. Division by zero still traps.
- Constant unit divisors and unsigned powers of two use simple integer instructions after safety checks.
- Legacy `str_startswith` and `str_endswith` compare 16 bytes at a time on x86-64 without copying the input.
- `Bytes.is_ascii_digit` checks eight bytes at a time on long inputs.
- `nx compile` verifies the staged cache result before replacing the output.
- `find_text` filters candidate positions with SSE2 or runtime-detected AVX2 on x86-64, with a scalar fallback.

[Before and after measurements](docs/PERFORMANCE.md#end-to-end-comparison) include search runtime, build latency and executable size.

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

Extract the complete archive for your platform and open a terminal in the extracted folder.
Use `sh ./install.sh` on Ubuntu 24.04, Debian 13 or macOS with Homebrew.
Use `.\install.ps1` in Windows PowerShell. The installers use system package
managers and can request administrator access. See [KIT.md](KIT.md) for installing
with existing dependencies. Start a new terminal, then run

```bash
nox --version
nox build hello.nx -o hello.exe
./hello.exe
```

Save this as hello.nx before building.

```nox
print("hello from Nox");
```

## Build by platform

The [self-hosted workflow](GITHUB.md) builds on Linux x86-64 and cross-compiles the
Windows x64 and macOS Intel and Apple Silicon drivers. Each kit is tested on its target
OS for object emission, native linking, execution and standard library imports after
installation. For graphical testing, the Linux runner uses X11 under Xvfb. Windows
and macOS use small native preview hosts to show a Nox-rendered canvas. See
[BUILDING.md](BUILDING.md) for runtime limitations. Platform signing is outstanding.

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

The compiler kits run on four native targets. Embedded, GPU and kernel evidence
remains scoped to emulators or software renderers. See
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
- **Integer vector fills.** Current source can check spare capacity once
  for simple range appends. See [eligibility and measurements](docs/PERFORMANCE.md#14-guarded-integer-range-fills).

## Cons and limitations

Read these before adopting Nox for production work:

- **Pre-1.0, not Stable.** 0.x minor bumps may break, with breaks recorded in
  [MIGRATION.md](MIGRATION.md) / [COMPATIBILITY.md](COMPATIBILITY.md).
- **Not a verified compiler.** Rocq proofs cover models and proved
  fragments; LLVM, the native bridge, runtime and frontend outside
  those fragments are trusted.
- **Platform limits.** LLVM and the native linker are external tools.
  Windows and macOS lack some host services, including Linux async fibers.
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
- [RELEASE-NOTES-0.122.2.md](RELEASE-NOTES-0.122.2.md) — this release
- [MIGRATION-NOX.md](MIGRATION-NOX.md) — NIX → Nox rename notes

See [CHANGELOG.md](CHANGELOG.md) and `docs/developer/history-*.md` for design history.
See [STRUCTURE.md](STRUCTURE.md) for the repository map.

## Contributing

Every commit from a person or an AI agent must follow the [Nox Zen](#nox-zen)
and pass the [formal verification and review requirements](CONTRIBUTING.md).
Include regression tests and proof evidence for changed behavior.
See [AGENTS.md](AGENTS.md) for agent guidance and the
[Code of Conduct](CODE_OF_CONDUCT.md) for participation rules.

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
