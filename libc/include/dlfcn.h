// SPDX-License-Identifier: MIT
#ifndef _NIX_DLFCN_H
#define _NIX_DLFCN_H
#define RTLD_LAZY 1
#define RTLD_NOW 2
#if defined(__APPLE__)
/* Darwin dyld values differ from glibc: using the glibc
   RTLD_LOCAL/RTLD_DEFAULT here made a bundled-header macOS
   driver dlopen with global-ish scope and probe dlsym(NULL)
   instead of RTLD_DEFAULT (item 24). */
#define RTLD_LOCAL 0x4
#define RTLD_GLOBAL 0x8
#define RTLD_NOLOAD 0x10
#define RTLD_NODELETE 0x80
#define RTLD_FIRST 0x100
#define RTLD_DEFAULT ((void *)-2)
#define RTLD_NEXT ((void *)-1)
#define RTLD_SELF ((void *)-3)
#define RTLD_MAIN_ONLY ((void *)-5)
#else
#define RTLD_GLOBAL 0x100
#define RTLD_LOCAL 0
#define RTLD_DEFAULT ((void *)0)
#define RTLD_NEXT ((void *)-1)
#endif
typedef struct {
    const char *dli_fname;
    void *dli_fbase;
    const char *dli_sname;
    void *dli_saddr;
} Dl_info;
int dladdr(const void *, Dl_info *);
void *dlopen(const char *, int);
void *dlsym(void *, const char *);
int dlclose(void *);
char *dlerror(void);
#endif
