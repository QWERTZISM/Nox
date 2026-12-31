# Bundled libc attribution and licenses (0.88)

Everything under `libc/` is original work written for Nox
Bootstrap and is licensed **GPL-2.0-only with the Nox runtime
exception**, the same terms as the rest of the tree (see the
top-level license files). That covers:

- the headers in `libc/include/`,
- the symbol lists in `libc/abilists/` (glibc/musl text
  abilists, mingw `.def` files, macOS `.tbd` stubs),
- the crt/startup sources in `libc/crt/`,
- the stub-generation code in `bootstrap/libc_link.c`.

## No third-party code or SDK content

No headers, source code, or binary content from glibc, musl,
mingw-w64, the Windows SDK, or the Apple SDK is included. The
headers declare the C/POSIX/Win32 interfaces from the public
standards and documented ABIs; the symbol lists record ABI
facts — symbol names, which library exports them, and (for
glibc) the oldest release providing each symbol. Symbol names
and ABI facts are not copyrightable expression, and the lists
were authored for this project.

For background only, the real libraries these stubs link
against at runtime carry their own licenses, which apply to
those libraries when a user runs a binary against them — not
to anything shipped here:

- glibc: LGPL-2.1-or-later (runtime library on the target).
- musl: MIT (runtime loader/library on the target).
- mingw-w64: various permissive licenses for its headers/
  import libraries — none of which are included here; the
  `.def` lists name documented Windows DLL exports
  (msvcrt.dll, kernel32.dll, ws2_32.dll, bcrypt.dll,
  advapi32.dll), which are part of Windows/Wine at runtime.
- macOS libSystem: Apple proprietary runtime; the `.tbd` text
  stubs here contain only symbol names from the documented
  ABI, no Apple SDK content.
- OpenSSL, sqlite3, zlib, bzip2, lzma: their own licenses
  apply to the real target libraries; only documented-API
  declarations and symbol names are included here.

Generated stub libraries (in `libc/cache/` or
`$NIX_LIBC_CACHE`) are build products of the lists above:
each symbol is a tiny return--1 function or zeroed data object.
They are link-time placeholders; the real target library
satisfies the dependency at runtime.
