# Cross-building with bundled libc stubs

## The problem

You want a binary for another machine — an aarch64 server, a
32-bit ARM board, Windows, macOS — but you do not have that
machine's SDK or sysroot installed, and installing a cross
toolchain for every target is heavy.

## Why this feature exists

Since 0.88 the tree ships license-clean target libc headers
and text symbol lists (glibc, musl, mingw, macOS libSystem),
and the driver generates stub import libraries on demand.
Cross-building needs zero SDK/sysroot setup; only `clang` and
`ld.lld` must be on PATH.

```text
./nxc build app.nx --target aarch64 -o app-aarch64
./nxc build app.nx --target armv7 --libc musl -o app-arm
./nxc build app.nx --target windows -o app.exe
./nxc build app.nx --target macos-arm64 -o app-mac
```

Targets: `x86_64`, `aarch64`, `armv7`, `riscv64`, `windows`,
`macos`, `macos-arm64`. `--libc glibc|musl|mingw|libsystem|
system` picks the flavor. Native x86_64 Linux keeps the
legacy `cc` path unless you pass `--libc glibc` or
`--libc musl`; `--libc system` (or `NIX_WINDOWS_CC` /
`NIX_MACOS_CC`) restores the old external-driver behavior.

glibc stubs carry the oldest symbol versions, so a binary
built today still runs on older glibc: hello references only
GLIBC_2.2.5 on x86_64 and GLIBC_2.17 on aarch64.

## What breaks without it

Before 0.88, cross `build` stopped at object files or needed
an external driver per target: a glibc sysroot for Linux
arches, a mingw installation for Windows, and
`NIX_MACOS_CC` pointing at a macOS-capable compiler for
Mach-O. A binary linked against the build host's glibc also
refused to start on older glibc (`GLIBC_2.38 not found`).
Bundled stubs remove the setup and pin the oldest symbol
versions.

## Exercise

Build hello for aarch64 and inspect its version references:

```text
./nxc build hello.nx --target aarch64 -o hello-aarch64
readelf --dyn-syms hello-aarch64 | grep -o 'GLIBC_[0-9.]*' | sort -Vu
```

Solution: the highest version is `GLIBC_2.17`, the aarch64
floor, even though the build host glibc is much newer. Try
`--libc musl` and check the interpreter with
`readelf -l hello-aarch64 | grep -A1 INTERP` — it names
`/lib/ld-musl-aarch64.so.1`.

## Common mistake

Assuming a link-labelled target is proven. A macOS binary
produced on Linux has only been linked, never run; a musl
binary needs a musl loader on the target. Test on the real
platform before shipping, and remember OpenSSL/sqlite3/
compression stubs are placeholders — the target needs the
real libraries at runtime.

## Honest limits

- Coverage is curated for the Nox runtime plus a broad
  C/POSIX surface, not the full libc. A missing symbol fails
  loudly at link time.
- OpenSSL/sqlite3/zlib/bzip2/lzma are link-time stubs on
  Linux; the real target libraries are needed at runtime.
- musl is dynamic-only. macOS binaries are produced on Linux
  and link-labelled only — test on a real Mac before
  shipping. Windows binaries here are Wine-tested, not
  native-tested.

Details: `libc/README.md` and `libc/LICENSES.md` in the tree.
