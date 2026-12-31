# Bundled libc headers and stub libraries (0.88)

Zig-inspired: the tree ships license-clean target libc headers and
text symbol lists, and the driver generates stub import libraries
on demand, so cross-building needs **zero SDK/sysroot setup** — no
cross glibc sysroot, no mingw installation, no Apple SDK.

    nxc build app.nx --target aarch64            # bundled glibc
    nxc build app.nx --target armv7 --libc musl  # bundled musl
    nxc build app.nx --target windows            # bundled mingw
    nxc build app.nx --target macos-arm64        # bundled libSystem
    nxc build app.nx --target x86_64 --libc glibc
    nxc build app.nx --target macos --libc system  # legacy driver

Targets: `x86_64`, `aarch64`, `armv7`, `riscv64`, `windows`,
`macos`, `macos-arm64`. `--libc glibc|musl|mingw|libsystem|system`
selects the flavor; defaults are bundled everywhere except native
x86_64 Linux, which keeps the legacy `cc` path unless
`--libc glibc|musl` is given. `NIX_WINDOWS_CC` / `NIX_MACOS_CC`
still select the legacy external-driver path, as does
`--libc system` (macOS system mode still requires
`NIX_MACOS_CC`).

## What is shipped

- `include/` — 63 original C headers: the C/POSIX surface the Nox
  runtime seams use, Win32/Winsock declarations, and minimal
  documented-API declarations for OpenSSL, sqlite3, zlib, bzip2,
  lzma, CommonCrypto and mach-o/dyld. Struct layouts are the
  documented target ABIs (measured per arch: `stat`, `pthread_*`,
  `ucontext_t`, `epoll_event`, `sigaction`, ...).
- `abilists/glibc.txt` — ~990 symbols with the oldest glibc
  version providing each (x86_64 baseline). The bridge raises
  versions to the arch floor (x86_64 2.2.5, armv7 2.4,
  aarch64 2.17, riscv64 2.27) and generates versioned stub
  `libc.so.6`/`libm.so.6`/`libpthread.so.0`/`libdl.so.2`/
  `librt.so.1`, so binaries reference the oldest symbol versions
  and run on older glibc than the build host. `stat`/`fstat`/
  `lstat` redirect to `__xstat`/`__fxstat`/`__lxstat` (the plain
  symbols only exist from glibc 2.33).
- `abilists/musl.txt` — ~975 symbols; dynamic linking against a
  stub `libc.musl-<arch>.so.1` with the standard musl interp
  paths. No static musl (that would need real musl objects).
- `abilists/mingw/*.def` — msvcrt/kernel32/ws2_32/bcrypt/
  advapi32 export lists; the bridge writes COFF short-import
  libraries itself (no dlltool). The C runtime is **msvcrt.dll**
  (single-CRT consistency, present on every Windows/Wine), not
  UCRT apisets; gaps (`snprintf`, `strdup`, `setenv`, ...) are
  provided by the bundled crt.
- `abilists/macos/*.tbd` — text stubs for libSystem (~950
  symbols), libsqlite3, libz, libbz2, generated from the
  documented ABI. No Apple SDK content.
- `abilists/extra-linux.txt` — OpenSSL/sqlite3/zlib/bzip2/lzma
  stub SONAMEs for link-time use on Linux.
- `crt/` — original startup assembly per Linux arch, init/fini
  array walkers, armv7 AEABI helpers, and the Windows crt
  (`mainCRTStartup`, TLS directory, `__chkstk`, stdio shim,
  POSIX wrappers).

Stub libraries are **generated**, never shipped as binaries:
into `libc/cache/<family>-<arch>/`, or `$NIX_LIBC_CACHE`, falling
back to `$TMPDIR/nix-libc-cache/...` when the install tree is not
writable. The runtime seams (`std/host.c`, `std/nx_host.c`,
`std/threads.c`, `std/audit.c`) are cross-compiled from source
against the bundled headers as needed, so backend/Nui apps link
cross-target too, not just hello-world.

## Requirements and honest limits

- External tools still required: `clang` and `ld.lld` on PATH
  (or `$NIX_CLANG`/`$NIX_LLD`). The claim is no SDK/sysroot/
  cross-driver setup, not no linker tools.
- Coverage is curated for the Nox runtime/seams plus a broad
  C/POSIX surface — not full glibc/musl/mingw/libSystem header
  or symbol completeness. Missing symbols fail loudly at link
  (`--no-undefined` on ELF/MinGW).
- Non-libc Linux dependencies (OpenSSL, sqlite3, zlib, bzip2,
  lzma) are link-time stubs returning -1/ENOSYS; real target
  libraries are required at runtime for TLS/sqlite/compression.
  Generated copies under `cache/.../runtime/` exist so emulator
  tests can load the binary; they are labelled ENOSYS, not
  implementations.
- musl is dynamic-only and, without a musl loader on the test
  host, link-labelled only. macOS is link-labelled only (Mach-O
  produced on Linux; no native macOS execution claimed).
  Windows binaries are Wine-executed in tests, not native
  Windows.
- glibc stubs always use the oldest version floor; there is no
  `--glibc-version` floor-raising option yet (Zig has one).
  Older-glibc evidence is version-reference based unless run on
  an older glibc.
- armv7 AEABI float conversion helpers go through double; a
  rare double-rounding difference vs hardware conversion is
  possible.
- Windows data imports are avoided (no pseudo-relocs); the crt
  defines `_environ`/`__argv` from `__getmainargs`. Referencing
  other CRT data symbols fails at link instead of importing a
  wrong address.

See `LICENSES.md` for attribution. Tests: `tests/libc.py`
(fixtures in `tests/fixtures/libc/`), with explicit SKIP lines
when clang/ld.lld/qemu/Wine are absent.
