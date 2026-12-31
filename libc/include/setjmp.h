// SPDX-License-Identifier: MIT
#ifndef _NIX_SETJMP_H
#define _NIX_SETJMP_H
#include "_nix_libc.h"
/* Opaque, oversized for every bundled target (glibc/musl/
   macOS/Windows jump buffers are all < 512 bytes); the
   real setjmp only writes within its own layout. */
typedef struct { long long _opaque[64]; } jmp_buf[1];
typedef struct { long long _opaque[64]; } sigjmp_buf[1];
int setjmp(jmp_buf);
void longjmp(jmp_buf, int);
int sigsetjmp(sigjmp_buf, int);
void siglongjmp(sigjmp_buf, int);
#endif
