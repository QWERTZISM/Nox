// SPDX-License-Identifier: MIT
#ifndef _NIX_ASSERT_H
#define _NIX_ASSERT_H
#ifdef NDEBUG
#define assert(expr) ((void)0)
#else
void __assert_fail(const char *, const char *, unsigned int, const char *);
#define assert(expr) ((expr) ? (void)0 : __assert_fail(#expr, __FILE__, __LINE__, __func__))
#endif
#endif
