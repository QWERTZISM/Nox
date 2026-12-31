# Building Nox Bootstrap 0.122.0 from source

The release zip is **source only**: it contains no prebuilt
`nixc`, `nxc-self` or `app.nx`. You build the compiler from the
extracted tree, then write your own `.nx` programs. This page is
the exact chain, verified by extracting the release zip and
following it literally.

## Requirements

- Linux host services require development headers and linker libraries.
  On Debian install libssl-dev libsqlite3-dev zlib1g-dev libbz2-dev
  liblzma-dev libbrotli-dev libzstd-dev libargon2-dev. Use Python 3.11+.
  (macOS: see "macOS compiler build" below; the Linux packages
  and `ldconfig` steps do not apply there.)

- A C compiler (`cc`, C17) and `make`.
- **LLVM 19.1 or 17** (preferred, in that order; 20.1 is the
  measured fallback). The Makefile finds LLVM through `ldconfig`
  (library `libLLVM.so.19.1`, or `libLLVM-17.so.1` for 17) and
  never silently picks an unmeasured newer LLVM. Override the
  choice with `LLVM_VERSION=19.1`, `LLVM_VERSION=17` or
  `LLVM_VERSION=20.1`, or point at a library directly with
  `LLVM_LIB=...`.
- `python3` for the `nx` launcher, the release script and the
  test gates (not needed just to compile a program).
- Only for cross-compiling / bundled-libc linking: `clang` and
  `ld.lld` on `PATH` (or `$NIX_CLANG` / `$NIX_LLD`). Native
  x86-64 Linux builds do not need them. On Debian/Ubuntu:
  `sudo apt install clang lld`.

Check what you have:

```bash
cc --version
ldconfig -p | grep -i llvm
```

## Build the self-hosted compiler

Open a terminal in the extracted `nox-self-hosted/` folder (the
one containing `Makefile`, `compiler.nx`, `collections_demo.nx`,
`bootstrap/`, `src/`, `std/`), then:

```bash
make nxc-self std/host.o std/nx_host.o nx-tools
./nxc-self --version
```

Expected version line (the LLVM version may read 17 or 20.1 on
your machine):

```text
Nox driver 0.122.0 (LLVM 19.1.1)
```

Plain `make` here builds nxc-self. Put the extracted nox-c-seed directory
beside nox-self-hosted, or use the alternatives in [START-HERE.md](START-HERE.md).

What the command above builds, in order:

```text
src/nix.c + src/backend.c          -> nixc        (C seed)
nixc  + bootstrap/driver.nx        -> nxc         (Nox frontend driver)
nxc   + bootstrap/rules|parser|lexer.nx
nixc  + bootstrap/hybrid.nx        -> nxc-hybrid
nxc-hybrid + compiler.nx           -> bootstrap/stage2.o
stage2.o + bootstrap/bridge.c + src/backend.c -> nxc-self
std/host.c                         -> std/host.o    (host services)
std/nx_host.c + std/nx_host/*.inc  -> std/nx_host.o (tier-2 seam)
project_native/package/imports.nx  -> nx-native, nx-pkg, nx-imports
                                      (the nx-tools targets)
```

`compiler.nx` is the compiler written in Nox; `nxc-hybrid`
compiles it into `bootstrap/stage2.o`, and `nxc-self` is that
object linked with the C bridge/backend. The C seed is only the
bootstrap entry — after this, Nox compiles Nox. Building
`std/host.o`, `std/nx_host.o` and `nx-tools` up front means
programs that use host services (files, sockets, TLS, sqlite,
the `std:nx/*` tier-2 modules, Nui windows) link without a
missing-object error, and the `nx` project tool works.

## Hello, Nox

Create `app.nx` in the same folder (it is your file; the zip
does not ship one):

```Nox
print("hello from Nox");
```

Build and run it:

```bash
./nxc-self build app.nx -o app
./app
```

Expected output:

```text
hello from Nox
```

A program that already ships in the tree, as a second check:

```bash
./nxc-self build collections_demo.nx -o demo
./demo
```

Expected output:

```text
42
-1
42
42
```

Note: `nxc-self build` refuses to overwrite an existing output
binary — `rm -f app` (or pick a new `-o` name) before rebuilding.

## Prove Nox builds Nox (byte-identical)

```bash
make selfhost-check
```

This rebuilds the compiler rules, parser and lexer and compares
them byte-for-byte, then has `nxc-self` recompile `compiler.nx`
to a stage-3 object, `cmp`s it against `bootstrap/stage2.o`,
links the stage-3 driver and runs `examples/mini_records.nx`.
Success ends with:

```text
Rebuilt compiler rules, parser and lexer are byte-identical
Stage 2 and 3 compiler objects are byte-identical. Stage 3 sample passed.
```

## Rebuild the compiler with itself later

```bash
make upgrade
```

Uses `./nxc-self` as the seed (no C frontend), builds three
generations, requires generations 2 and 3 to be byte-identical,
and leaves the result as `./nxc-next`. To upgrade from an older
release's driver instead:
`make upgrade SEED=/path/to/old/nxc-self` (supported upgrade
window: 0.48+; older drivers need one fresh C-seed build first).

## Full test gates

```bash
make test
```

This is the full gate suite (12,378 PASS, 4 skipped at 0.109;
see CHANGELOG.md for the current count). It takes a long time
and is **not** needed just to build and use the compiler.
Skipped checks (for example a missing `gdb`, real-gRPC tooling
or a live MySQL server) are reported as skipped, never counted
as PASS.

## Troubleshooting

### `make` only produced `nixc`, where is `nxc-self`?

In nox-c-seed, make produces nixc. Change to ../nox-self-hosted and run:

```bash
make nxc-self std/host.o std/nx_host.o nx-tools
```

### `std/host.o: No such file or directory` / "run make nx-tools to enable host services"

The program you built uses host services, but the host object
was never built (`make nxc-self` alone does not build it). In
the `nox-self-hosted/` folder:

```bash
make std/host.o std/nx_host.o
make nx-tools
```

then rebuild your program.

### `ld.lld: not found` (it is not a DLL)

`ld.lld` is the LLVM linker, needed only for cross-compiling
and bundled-libc linking (and by some standalone proofs). It is
not a Windows DLL and nothing is corrupted. Install it and
`clang`, or point the driver at your copies:

```bash
sudo apt install clang lld        # Debian/Ubuntu
# or: export NIX_CLANG=/path/to/clang NIX_LLD=/path/to/ld.lld
```

Native x86-64 Linux builds (`./nxc-self build app.nx -o app`)
do not need `ld.lld`.

### Link fails with an LLVM error, or the wrong LLVM is picked

The Makefile prefers LLVM 19.1, then 17, then the measured
fallback 20.1, and fails loudly at link time if none is found —
it never silently uses a newer unmeasured LLVM. Check
`ldconfig -p | grep -i llvm`, install LLVM 19.1 or 17, or force
the choice: `make nxc-self LLVM_VERSION=19.1`.

### Still stuck?

Send the full terminal output of the failing command plus:

```bash
cc --version
ldconfig -p | grep -i llvm
uname -a
```

and the failure can be matched exactly. Native Windows
execution is not yet proven (Wine evidence only) and native
macOS execution is owed a real Mac (cross-compile/link
evidence only, item 24); the verified build host is x86-64
Linux. Nox Bootstrap is not stable/1.0 yet.

## Windows compiler build (item 23, mingw cross-compile)

The compiler itself cross-builds for Windows with mingw-w64
(MSVC is not claimed):

```bash
make nxc-self std/host.o std/nx_host.o nx-tools   # Linux driver first
make windows-driver MINGW_CC=x86_64-w64-mingw32-gcc
```

This produces `dist-windows/nxc-self.exe` and `nixc.exe`
(PE32+ x86-64) plus Windows runtime objects in
`dist-windows/std/`. Verified under Wine 9.0: `--version`,
`check` (hello and collections_demo) and `ir` run; `build`/`obj`
additionally need `libLLVM.dll` (LLVM 19.1, 17 or 20.1) placed
beside `nxc-self.exe` or named by `NIX_LLVM_LIB` — without it
the driver reports exactly that and `--version` still works.
No Windows libLLVM is bundled in the source zip. The Windows
kit (exe + `std/` sources and Windows objects + `libc/` + `nx`
launcher with `nx.cmd` shim + `install.ps1`) installs to
`%LOCALAPPDATA%\Programs\Nox`; Python 3.11+ is
required for `nx`. Labelled limits: native Windows execution
is owed a user smoke test; TLS/sqlite/compression/async seam
functions return ENOSYS on Windows (no OpenSSL/sqlite/zlib
dependency); programs using the tier-2 seam may need
`libwinpthread-1.dll` beside them; long/Unicode paths over
260 chars are unsupported.

## macOS compiler build (item 24)

Two routes. Neither is executed on a real Mac yet: native
macOS execution, signing and notarization are owed a Mac and
are not claimed. The driver defaults to the host target
(`macos` on Intel, `macos-arm64` on Apple silicon), so plain
`build` needs no `--target` on a Mac.

### Native source build on a Mac (instructions verified against the tree, not yet run on a Mac)

Install Xcode Command Line Tools (C compiler, SDK headers,
sqlite3/zlib/bz2 system libraries) and a measured LLVM:

```bash
xcode-select --install
brew install llvm@19 python@3.12
export NIX_LLVM_LIB="$(brew --prefix llvm@19)/lib/libLLVM.dylib"
make nxc-self std/host.o std/nx_host.o nx-tools
./nxc-self --version
./nxc-self build collections_demo.nx -o demo
./demo
make selfhost-check
```

Expected: version line naming LLVM 19.1.x (or "LLVM not
loaded" if `NIX_LLVM_LIB` is wrong — `check`/`ir` still work,
`build`/`obj` report the paths tried), demo output
`42 / -1 / 42 / 42`, and the byte-identical selfhost lines
above. The Makefile also probes Homebrew `llvm@19`, then
`llvm@17`, then `llvm@20` automatically; `NIX_LLVM_LIB`
overrides, and a `libLLVM.dylib` placed beside `nxc-self` is
found too. Apple clang's own LLVM is not a supported
`libLLVM` (no stable C-API dylib); use the Homebrew one.
`nx-native` links no `-lcrypto` on macOS (host SHA uses
CommonCrypto).

### Cross-compile from Linux (verified here, unsigned, unexecuted)

```bash
make nxc-self std/host.o std/nx_host.o nx-tools   # Linux driver first
make macos-driver MACOS_CLANG=clang MACOS_LLD=ld.lld
file dist-macos/x86_64/nxc-self dist-macos/arm64/nxc-self
```

This needs no Apple SDK: the stage-2 compiler object is
emitted by the Linux driver (`--target macos` /
`macos-arm64`), the C seed/bridge/backend and runtime seams
are compiled with `clang --target=<arch>-apple-darwin
-mmacosx-version-min=13.0` against the bundled headers in
`libc/include/`, and `ld.lld -flavor darwin` links against
the bundled abilists in `libc/abilists/macos/`. Output:
`dist-macos/{x86_64,arm64}/nxc-self` + `nixc` (Mach-O 64-bit)
plus runtime objects in `dist-macos/<arch>/std/`. The
binaries are **unsigned**; Gatekeeper will quarantine
downloaded copies and no notarization is claimed. On the Mac
they still need `libLLVM.dylib` (19.1, 17 or 20.1) beside the
driver or via `NIX_LLVM_LIB` for `build`/`obj`.

### Labelled macOS capability limits

- TLS/X.509/EC seam functions return ENOSYS (-38) on macOS:
  there is no OpenSSL dependency and no Secure Transport port
  yet. lzma/brotli/zstd/argon2 seam functions likewise return
  ENOSYS; sqlite3, zlib and bz2 use the system libraries.
- Async/fiber runtime functions are ENOSYS stubs on macOS
  (the Linux epoll/fiber runtime is not ported); the kqueue
  reactor, sockets, subprocess and filesystem seams
  cross-compile but have never executed on macOS.
- The def-level incremental cache (`nx compile` defcache) is
  Linux/ELF-only; on macOS `nx compile` uses the whole-closure
  cache plus the ordinary driver build.
- `--race` uses Apple ld's `-no_pie` spelling; TSan runtime
  availability on macOS is unproven.
