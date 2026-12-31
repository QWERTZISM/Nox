// SPDX-License-Identifier: MIT
// Bundled libc cross-linking (0.88): see libc/README.md.
#ifndef NIX_LIBC_LINK_H
#define NIX_LIBC_LINK_H
// Returns 0 on success, 1 on error (message printed), 2 when the
// legacy system-driver path should be used instead.
/* lib_mask: seam libraries the program references
   (bridge.c LIB_* bits: 1 ssl, 2 crypto, 4 sqlite, 8 z,
   16 bz2, 32 lzma; 63 = all, the non-ELF fallback). */
int nix_libc_link(const char *output, const char *object,
                  const char *triple, const char *flavor,
                  int threads, int tracked, int host, int nx_host,
                  const char *root, int lib_mask, int debug);
#endif
