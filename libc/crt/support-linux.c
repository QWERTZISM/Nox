// SPDX-License-Identifier: MIT
// Bundled crt support (0.88), original. The startup assembly
// passes nix_crt_init/nix_crt_fini to __libc_start_main: older
// glibc calls them to run .preinit_array/.init_array and
// registers fini for .fini_array; glibc >= 2.34 and musl run
// the arrays themselves and ignore the parameters. Either way
// constructors run exactly once.
typedef void (*nix_crt_fn)(int, char **, char **);
extern nix_crt_fn __preinit_array_start[] __attribute__((weak));
extern nix_crt_fn __preinit_array_end[] __attribute__((weak));
extern nix_crt_fn __init_array_start[] __attribute__((weak));
extern nix_crt_fn __init_array_end[] __attribute__((weak));
extern nix_crt_fn __fini_array_start[] __attribute__((weak));
extern nix_crt_fn __fini_array_end[] __attribute__((weak));
void nix_crt_init(int argc, char **argv, char **envp) {
    if (__preinit_array_start)
        for (nix_crt_fn *fn = __preinit_array_start;
             fn < __preinit_array_end; fn++)
            if (*fn) (*fn)(argc, argv, envp);
    if (__init_array_start)
        for (nix_crt_fn *fn = __init_array_start;
             fn < __init_array_end; fn++)
            if (*fn) (*fn)(argc, argv, envp);
}
void nix_crt_fini(void) {
    if (__fini_array_start)
        for (nix_crt_fn *fn = __fini_array_end; fn > __fini_array_start;) {
            fn--;
            if (*fn) (*fn)(0, (char **)0, (char **)0);
        }
}
__attribute__((visibility("hidden"))) void *__dso_handle = &__dso_handle;

/* glibc/musl provide atexit via the nonshared archive / static
 * side; the shared object exports __cxa_atexit. Provide atexit
 * here so bundled linking needs no archive. */
extern int __cxa_atexit(void (*fn)(void *), void *arg, void *dso);
static void run_atexit_fn(void *fn) { ((void (*)(void))fn)(); }
int atexit(void (*fn)(void)) {
    return __cxa_atexit(run_atexit_fn, (void *)fn, __dso_handle);
}
