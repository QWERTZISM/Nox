// SPDX-License-Identifier: MIT
// Minimal original declarations: mallinfo2 heap statistics
// (glibc 2.33+) used by the pprof seam, malloc_trim used
// by the clean-page trim seam (tranche D: its absence
// broke bundled seam recompilation). Not a libc header.
#ifndef _NIX_MALLOC_H
#define _NIX_MALLOC_H
#include <stddef.h>
struct mallinfo2 {
    size_t arena;
    size_t ordblks;
    size_t smblks;
    size_t hblks;
    size_t hblkhd;
    size_t usmblks;
    size_t fsmblks;
    size_t uordblks;
    size_t fordblks;
    size_t keepcost;
};
struct mallinfo2 mallinfo2(void);
int malloc_trim(size_t pad);
#endif
