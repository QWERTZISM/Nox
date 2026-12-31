// SPDX-License-Identifier: MIT
#ifndef _NIX_UCONTEXT_H
#define _NIX_UCONTEXT_H
#include "_nix_libc.h"
#include <signal.h>
// ucontext_t is ABI: glibc/musl allocate the full machine context.
// Only uc_link/uc_stack are named; the rest is opaque space sized
// and positioned to the target layout.
#if defined(_NIX_MACOS)
typedef struct __darwin_mcontext *mcontext_t;
typedef struct ucontext {
    int uc_onstack;
    unsigned int uc_sigmask;
    stack_t uc_stack;
    struct ucontext *uc_link;
    size_t uc_mcsize;
    mcontext_t uc_mcontext;
} ucontext_t;
#elif defined(_NIX_ARCH_X86_64)
typedef struct ucontext {
    unsigned long uc_flags;
    struct ucontext *uc_link;
    stack_t uc_stack;
    char __mcontext[256];
    sigset_t uc_sigmask;
    char __fpregs[512];
    char __reserved[32];
} ucontext_t;
#elif defined(_NIX_ARCH_AARCH64)
typedef struct ucontext {
    unsigned long uc_flags;
    struct ucontext *uc_link;
    stack_t uc_stack;
    sigset_t uc_sigmask;
    char __pad[8];
    char __mcontext[4384];
} ucontext_t;
#elif defined(_NIX_ARCH_RISCV64)
typedef struct ucontext {
    unsigned long uc_flags;
    struct ucontext *uc_link;
    stack_t uc_stack;
    sigset_t uc_sigmask;
    char __pad[8];
    char __mcontext[784];
} ucontext_t;
#else
typedef struct ucontext {
    unsigned long uc_flags;
    struct ucontext *uc_link;
    stack_t uc_stack;
    char __mcontext[84];
    sigset_t uc_sigmask;
    char __reserved[512];
} ucontext_t;
#endif
int getcontext(ucontext_t *);
int setcontext(const ucontext_t *);
void makecontext(ucontext_t *, void (*)(void), int, ...);
int swapcontext(ucontext_t *, const ucontext_t *);
#endif
