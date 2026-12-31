// SPDX-License-Identifier: MIT
#ifndef NIX_BACKEND_H
#define NIX_BACKEND_H
enum { NX_FREE=1, NX_ALLOCATOR=2, NX_RACE=4, NX_EXE=8 };
void generate(const char *ir,const char *triple,char *file,int mode,int opt,int flags,const char *cpu);
/* Lazy libLLVM (0.122 tranche B): the driver no longer carries
   a DT_NEEDED on libLLVM, so check/ast/tir/ir/cfg, --help and
   frontend errors never map it. generate() and
   nix_backend_version() load it on first use (dlopen, see
   backend.c); nix_backend_preload() starts that load on a
   background thread so it overlaps the frontend in
   build/obj/lib/asm modes. Preload failure is deferred: it is
   only reported if the backend is actually reached. */
void nix_backend_preload(void);
int generate_batch(const char *manifest);
int nix_backend_version(void);
#endif
