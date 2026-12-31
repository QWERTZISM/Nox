// SPDX-License-Identifier: MIT
// Bundled libc headers (0.88): original declarations written from
// the C/POSIX standards and the documented ABI of each target
// (glibc, musl, mingw-w64/msvcrt, libSystem). No header text is
// copied from any libc or SDK. See libc/README.md and
// libc/LICENSES.md. Layouts that are ABI (struct stat, pthread
// types, ucontext, Win32 structs) follow the target ABI exactly;
// opaque types stay opaque.
#ifndef _NIX_LIBC_H
#define _NIX_LIBC_H
#if defined(__x86_64__)
#define _NIX_ARCH_X86_64 1
#elif defined(__aarch64__) || defined(__arm64__)
#define _NIX_ARCH_AARCH64 1
#elif defined(__arm__)
#define _NIX_ARCH_ARM32 1
#elif defined(__riscv) && __riscv_xlen == 64
#define _NIX_ARCH_RISCV64 1
#endif
#if defined(_WIN32)
#define _NIX_WINDOWS 1
#elif defined(__APPLE__)
#define _NIX_MACOS 1
#elif defined(NX_LIBC_MUSL)
#define _NIX_MUSL 1
#else
#define _NIX_GLIBC 1
#endif
// Word-size facts per target ABI. armv7 glibc defaults to 32-bit
// off_t/time_t (the historical armhf ABI); musl armv7 uses 64-bit
// time_t/off_t. Windows is LLP64.
#if defined(_NIX_ARCH_ARM32) && defined(_NIX_GLIBC)
#define _NIX_OFF64 0
#define _NIX_TIME64 0
#else
#define _NIX_OFF64 1
#define _NIX_TIME64 1
#endif
#endif
