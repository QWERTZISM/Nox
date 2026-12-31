# Install and build (0.122.0)

The release zip is **source only**: it contains no prebuilt
`nixc`, `nxc-self`, or `app.nx`. You build the compiler from the
extracted tree, then write your own `.nx` programs. This page
summarises [BUILDING.md](../../BUILDING.md), the exact chain
verified by extracting the release zip and following it
literally, and states which parts are verified where. Version
0.122.0 is not Stable; the publish destination is
github.com/QWERTZISM/Nox, so there is no download URL to give here and none
is invented.

## Linux (verified native host)

Requirements:

- A C compiler (`cc`, C17) and `make`.
- **LLVM 19.1 or 17** (preferred, in that order; 20.1 is the
  measured fallback). The Makefile finds LLVM through `ldconfig`
  and never silently picks an unmeasured newer LLVM. Override
  with `LLVM_VERSION=19.1`, `LLVM_VERSION=17`, or
  `LLVM_VERSION=20.1`, or point at a library with `LLVM_LIB=...`.
- Host-service development headers/libraries. On Debian:
  `libssl-dev libsqlite3-dev zlib1g-dev libbz2-dev liblzma-dev
  libbrotli-dev libzstd-dev libargon2-dev`.
- Python 3.11+ for the `nx` launcher, release script, and test
  gates (not needed just to compile a program).
- Only for cross-compiling / bundled-libc linking: `clang` and
  `ld.lld` on `PATH` (or `$NIX_CLANG` / `$NIX_LLD`). Native
  x86-64 Linux builds do not need them.

Build the self-hosted compiler from the extracted folder (the
one containing `Makefile`, `compiler.nx`, `bootstrap/`, `src/`,
`std/`):

```bash
make nxc-self std/host.o std/nx_host.o nx-tools
./nxc-self --version
```

Expected version line (the LLVM version may read 17 or 20.1 on
your machine): `Nox driver 0.122.0 (LLVM 19.1.1)`. Plain
`make` builds only `nixc`, the C seed — step 1 of the
bootstrap, not the finished compiler — so ask for `nxc-self` by
name. Building `std/host.o`, `std/nx_host.o`, and `nx-tools` up
front means programs using host services link without a
missing-object error and the `nx` project tool works.

Hello, Nox — create `app.nx` in the same folder (the zip does
not ship one):

```Nox
print("hello from Nox");
```
```output
hello from Nox
```

```bash
./nxc-self build app.nx -o app
./app
```

A second check with a program that ships in the tree:
`./nxc-self build collections_demo.nx -o demo && ./demo` prints
`42`, `-1`, `42`, `42`. Note that `nxc-self build` refuses to
overwrite an existing output binary; remove it or pick a new
`-o` name before rebuilding. The hello program is 6,120 B.

Prove Nox builds Nox, byte-identical:

```bash
make selfhost-check
```

Success ends with the rebuilt compiler rules/parser/lexer and
the stage-2/stage-3 compiler objects reported byte-identical,
and the stage-3 sample passed. `make upgrade` later rebuilds
the compiler with itself (three generations, generations 2 and
3 byte-identical, result `./nxc-next`; supported upgrade window
0.48+). `make test` is the full gate suite; it takes a long
time, is not needed just to build and use the compiler, and
skipped checks are reported as skipped, never counted as PASS.
No clean full gate is claimed at 0.122.0; see
[changelog and release](changelog-release.md).

## Windows (cross-built kit, Wine-checked, native owed)

The compiler cross-builds for Windows with mingw-w64 (MSVC is
not claimed), from a Linux host with the Linux driver built
first:

```bash
make nxc-self std/host.o std/nx_host.o nx-tools
make windows-driver MINGW_CC=x86_64-w64-mingw32-gcc
```

This produces `dist-windows/nxc-self.exe` and `nixc.exe`
(PE32+ x86-64) plus Windows runtime objects in
`dist-windows/std/`. The Windows kit (exe, `std/` sources and
Windows objects, `libc/`, `nx` launcher with `nx.cmd` shim, and
`install.ps1`) installs to `%LOCALAPPDATA%\Programs\Nox`;
Python 3.11+ is required for `nx`. Verified under Wine:
`--version`, `check`, and `ir` run. **`build`/`obj`
additionally need `libLLVM.dll`** (LLVM 19.1, 17, or 20.1)
placed beside `nxc-self.exe` or named by `NIX_LLVM_LIB`;
without it the driver reports exactly that and `--version`
still works. No Windows libLLVM is bundled in the source zip.
**Native Windows execution is owed a user smoke test** and is
not claimed. Labelled limits: TLS/sqlite/compression/async seam
functions return ENOSYS on Windows, tier-2 programs may need
`libwinpthread-1.dll` beside them, and long/Unicode paths over
260 characters are unsupported.

## macOS (cross-built Mach-O, unexecuted, native owed)

Two routes; **neither is executed on a real Mac yet**, and
signing/notarization are not claimed. The driver defaults to
the host target (`macos` on Intel, `macos-arm64` on Apple
silicon), so plain `build` needs no `--target` on a Mac.

Native source build on a Mac (instructions verified against
the tree, not yet run on a Mac): install Xcode Command Line
Tools and a measured LLVM, then build as on Linux. The
Makefile probes Homebrew `llvm@19`, then `llvm@17`, then
`llvm@20`; `NIX_LLVM_LIB` overrides, and a `libLLVM.dylib`
beside `nxc-self` is found too. Apple clang's own LLVM is not a
supported `libLLVM`; use the Homebrew one. The Linux packages
and `ldconfig` steps do not apply on macOS.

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

Cross-compile from Linux (verified here, unsigned,
unexecuted): with the Linux driver built first,
`make macos-driver MACOS_CLANG=clang MACOS_LLD=ld.lld` produces
Mach-O 64-bit `dist-macos/x86_64/nxc-self` and
`dist-macos/arm64/nxc-self` (plus `nixc` and runtime objects),
needing no Apple SDK. The binaries are unsigned; Gatekeeper
will quarantine downloaded copies. On the Mac they still need
`libLLVM.dylib` (19.1, 17, or 20.1) beside the driver or via
`NIX_LLVM_LIB` for `build`/`obj`. Labelled capability limits
(ENOSYS seams, async stubs, Linux-only definition cache) are in
[targets](targets.md).

## Troubleshooting

- `make` only produced `nixc`: expected; run the full chain
  `make nxc-self std/host.o std/nx_host.o nx-tools`.
- `std/host.o: No such file or directory`: the program uses
  host services but the host object was never built; run
  `make std/host.o std/nx_host.o` and `make nx-tools`, then
  rebuild the program.
- `ld.lld: not found`: it is the LLVM linker, needed only for
  cross-compiling and bundled-libc linking, not a Windows DLL;
  install `clang` and `lld`, or set `NIX_CLANG`/`NIX_LLD`.
- Wrong LLVM picked: check `ldconfig -p | grep -i llvm` on
  Linux, install LLVM 19.1 or 17, or force
  `make nxc-self LLVM_VERSION=19.1`. The Makefile fails loudly
  rather than silently using a newer unmeasured LLVM.
