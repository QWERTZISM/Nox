// SPDX-License-Identifier: MIT
#ifndef NIX_ALLOCATOR_H
#define NIX_ALLOCATOR_H
#include <stddef.h>
// Supply these functions when linking objects compiled with --custom-allocator.
// Follow C calloc/realloc/free contracts, including zeroing and alignment.
void *nix_rt_calloc(size_t count, size_t size);
void *nix_rt_realloc(void *ptr, size_t bytes);
void nix_rt_free(void *ptr);
#endif
