# 0.88 — Bundled libc headers/stubs

Zig-inspired tranche: cross-build hello/backend/Nui for every
target with zero SDK/sysroot setup. Not stable/1.0.

## How it works

- `libc/include/` — 63 original headers (C/POSIX, Win32/
  Winsock, minimal OpenSSL/sqlite3/zlib/bzip2/lzma/
  CommonCrypto/mach-o declarations). Struct layouts are the
  documented per-arch ABIs, measured against cross sysroots
  during development (stat, pthread_*, ucontext_t,
  epoll_event, sigaction, dirent, addrinfo, ...).
- `libc/abilists/` — text symbol lists authored from ABI
  facts: glibc (~990 symbols, oldest version each; bridge
  raises to arch floor 2.2.5/2.4/2.17/2.27 and emits
  versioned stub shared libraries), musl (~975, dynamic
  stub `libc.musl-<arch>.so.1`), mingw `.def` lists (bridge
  writes COFF short-import libraries itself; msvcrt.dll is
  the C runtime, crt provides the gaps), macOS `.tbd` stubs
  (libSystem ~950 symbols; no Apple SDK content), and
  extra-linux stubs for OpenSSL/sqlite3/zlib/bzip2/lzma.
- `libc/crt/` — original startup assembly per Linux arch,
  init/fini walkers, armv7 AEABI helpers (hard-float tag
  matters: the loader rejects soft-float stubs), Windows
  crt (mainCRTStartup, TLS directory, __chkstk, stdio shim
  over `__iob_func`, POSIX wrappers, no data imports).
- `bootstrap/libc_link.c` — the generation/link engine:
  cache in `libc/cache/<family>-<arch>/` or
  `$NIX_LIBC_CACHE` (TMPDIR fallback), stamp-versioned;
  seams cross-compiled from source against bundled headers;
  `ld.lld` links directly (ELF/MinGW `--no-undefined`,
  Mach-O via `-flavor darwin`).
- Driver: `--libc glibc|musl|mingw|libsystem|system`;
  bundled by default cross-target, legacy `cc` native
  x86_64, `NIX_WINDOWS_CC`/`NIX_MACOS_CC`/`--libc system`
  restore external drivers. Seed `nixc` accepts
  `--libc glibc|musl` for object triple selection.

## Evidence and limits

`tests/libc.py` (35 checks): hello builds all 7 targets,
runs native x86_64 / qemu aarch64+armv7+riscv64 / Wine
windows, macOS link-labelled with libSystem load command,
glibc ceilings 2.2.5 (x86_64) and 2.17 (aarch64), musl
link+interp all 4 Linux arches, backend qemu+Wine execute
and macos-arm64 link, Nui qemu execute and macos link,
bundled headers compile for three triples, labelled errors.
Missing clang/ld.lld/qemu/Wine become explicit SKIPs.

Limits: clang+ld.lld still required; curated coverage, not
full libc; extra-library stubs are ENOSYS at runtime (real
target libs required for TLS/sqlite/compression); musl
dynamic-only and link-labelled without a loader; macOS
link-labelled only; Windows Wine-executed, not native; no
`--glibc-version` floor-raising option; armv7 float
conversion via double can double-round rarely. Attribution:
`libc/LICENSES.md`.
