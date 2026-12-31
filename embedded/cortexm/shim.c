/* SPDX-License-Identifier: MIT
 * Item 19 workstream D: TRUSTED SHIM for the Cortex-M
 * firmware (QEMU lm3s6965evb only). The Nox cortex-m
 * object currently needs none of these (zero undefined
 * symbols, measured); they are provided so the link has
 * defined halt behaviour if a future object references
 * them, and the same shim links the C comparison.
 * --gc-sections drops them when unreferenced, so they do
 * not inflate either size. */
#include <stddef.h>

void abort(void)
{
    for (;;) {
    }
}

void *memcpy(void *dst, const void *src, size_t n)
{
    unsigned char *d = dst;
    const unsigned char *s = src;
    while (n--) {
        *d++ = *s++;
    }
    return dst;
}

void *memset(void *dst, int c, size_t n)
{
    unsigned char *d = dst;
    while (n--) {
        *d++ = (unsigned char)c;
    }
    return dst;
}
