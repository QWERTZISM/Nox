// SPDX-License-Identifier: MIT
#ifndef _NIX_STDDEF_H
#define _NIX_STDDEF_H
typedef __SIZE_TYPE__ size_t;
typedef __PTRDIFF_TYPE__ ptrdiff_t;
typedef __WCHAR_TYPE__ wchar_t;
#ifndef NULL
#define NULL ((void *)0)
#endif
typedef struct { long long __ll; long double __ld; void *__p; } max_align_t;
#define offsetof(type, member) __builtin_offsetof(type, member)
#endif
