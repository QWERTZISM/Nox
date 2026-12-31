// SPDX-License-Identifier: MIT
// Bundled mingw crt (0.88), original. Provides mainCRTStartup,
// __main (constructor walk), TLS directory, stack probe and the
// POSIX-ish wrappers msvcrt.dll does not export (snprintf,
// strdup, access, setenv, ...). Imports are msvcrt.dll +
// kernel32/ws2_32/bcrypt via the bundled .def files; no
// mingw-w64 code or headers are included. __acrt_iob_func is
// shimmed over msvcrt __iob_func so a single CRT instance owns
// stdio (FILE layout stride 48 bytes on x86_64 msvcrt).
#include <stddef.h>
#include <stdarg.h>
#include <string.h>
#include <stdlib.h>
#include <stdio.h>

typedef unsigned long DWORD;
typedef void *HANDLE;
__declspec(dllimport) void __stdcall ExitProcess(unsigned int);
__declspec(dllimport) unsigned long __stdcall GetCurrentProcessId(void);
__declspec(dllimport) int __stdcall SetEnvironmentVariableA(const char *,
                                                           const char *);
__declspec(dllimport) void __set_app_type(int);
__declspec(dllimport) void __getmainargs(int *, char ***, char ***,
                                        int, void *);
__declspec(dllimport) void *_iob(void);
extern void *__iob_func(void);
extern int _access(const char *, int);
extern int _chdir(const char *);
extern int _mkdir(const char *);
extern int _rmdir(const char *);
extern int _unlink(const char *);
extern int _getpid(void);
extern int _putenv_s(const char *, const char *);
extern int _vsnprintf(char *, size_t, const char *, va_list);
extern int _vscprintf(const char *, va_list);
extern unsigned long long _strtoui64(const char *, char **, int);
extern long long _strtoi64(const char *, char **, int);
extern char *_strdup(const char *);
int main(int, char **);

// ---- TLS directory -------------------------------------------------
unsigned long _tls_index = 0;
/* item28-B: without section pragmas ld.lld merged .tls$AAA/
   .tls$ZZZ into .data in reverse order, so the TLS directory
   had start > end and Wine faulted copying the template
   (free(): invalid pointer / AV past image end). */
__attribute__((section(".tls$AAA"), used)) char __tls_start = 0;
__attribute__((section(".tls$ZZZ"), used)) char __tls_end = 0;
static void __stdcall nix_tls_callback(void *handle, DWORD reason,
                                       void *reserved) {
    (void)handle; (void)reason; (void)reserved;
}
static void *nix_tls_callbacks[] = { (void *)nix_tls_callback, 0 };
typedef struct {
    unsigned long long start, end, index, callbacks;
    unsigned long zero_fill, characteristics;
} nix_tls_directory;
__attribute__((section(".rdata$T"), used))
const nix_tls_directory _tls_used = {
    (unsigned long long)&__tls_start,
    (unsigned long long)&__tls_end,
    (unsigned long long)&_tls_index,
    (unsigned long long)nix_tls_callbacks,
    0, 0
};

// ---- stack probe ---------------------------------------------------
// __chkstk_ms: rax = bytes to probe; touch each page below rsp.
__asm__(
    ".text\n"
    ".globl ___chkstk_ms\n"
    ".globl __chkstk_ms\n"
    ".globl __chkstk\n"
    "___chkstk_ms:\n"
    "__chkstk_ms:\n"
    "__chkstk:\n"
    "    pushq %rcx\n"
    "    pushq %rax\n"
    "    cmpq $0x1000, %rax\n"
    "    leaq 24(%rsp), %rcx\n"
    "    jb 2f\n"
    "1:  subq $0x1000, %rcx\n"
    "    orq $0, (%rcx)\n"
    "    subq $0x1000, %rax\n"
    "    cmpq $0x1000, %rax\n"
    "    ja 1b\n"
    "2:  subq %rax, %rcx\n"
    "    orq $0, (%rcx)\n"
    "    popq %rax\n"
    "    popq %rcx\n"
    "    ret\n");

// ---- constructors --------------------------------------------------
// clang/mingw emits C constructors into .CRT$XCU; lld sorts the
// .CRT$X* sections and provides the boundary symbols below.
typedef void (*nix_ctor)(void);
extern nix_ctor __crt_xcu_start[] __attribute__((weak));
extern nix_ctor __crt_xcu_end[] __attribute__((weak));
extern nix_ctor __CTOR_LIST__[] __attribute__((weak));
static int nix_ctors_done = 0;
void __main(void) {
    if (nix_ctors_done) return;
    nix_ctors_done = 1;
    if (__crt_xcu_start)
        for (nix_ctor *fn = __crt_xcu_start; fn < __crt_xcu_end; fn++)
            if (*fn) (*fn)();
    if (__CTOR_LIST__) {
        // __CTOR_LIST__[0] is the count (or -1); entries follow,
        // terminated by 0. Walk from the end like gcc crtbegin.
        nix_ctor *list = __CTOR_LIST__;
        long count = (long)list[0];
        if (count == -1) {
            count = 0;
            while (list[count + 1]) count++;
        }
        for (long i = count; i >= 1; i--)
            if (list[i]) list[i]();
    }
}

char **_environ = 0;
char **__argv = 0;
int mainCRTStartup(void) {
    int argc = 0;
    char **argv = 0, **env = 0;
    __set_app_type(1);  // _CONSOLE_APP
    __getmainargs(&argc, &argv, &env, 0, (void *)0);
    _environ = env;
    __argv = argv;
    __main();
    int result = main(argc, argv);
    exit(result);
    return result;
}

// ---- msvcrt gaps ---------------------------------------------------
FILE *__acrt_iob_func(unsigned int index) {
    // msvcrt _iobuf array: stdin/stdout/stderr at stride 48.
    return (FILE *)((char *)__iob_func() + index * 48);
}
int vsnprintf(char *buf, size_t size, const char *fmt, va_list ap) {
    int needed = _vscprintf(fmt, ap);
    if (size) {
        int written = _vsnprintf(buf, size, fmt, ap);
        if (written < 0 && size > 0) buf[size - 1] = 0;
    }
    return needed;
}
int snprintf(char *buf, size_t size, const char *fmt, ...) {
    va_list ap;
    va_start(ap, fmt);
    int result = vsnprintf(buf, size, fmt, ap);
    va_end(ap);
    return result;
}
char *strdup(const char *s) { return _strdup(s); }
char *strndup(const char *s, size_t n) {
    size_t len = strlen(s);
    if (len > n) len = n;
    char *copy = (char *)malloc(len + 1);
    if (copy) { memcpy(copy, s, len); copy[len] = 0; }
    return copy;
}
int access(const char *path, int mode) { return _access(path, mode); }
int chdir(const char *path) { return _chdir(path); }
int mkdir(const char *path, int mode) { (void)mode; return _mkdir(path); }
int rmdir(const char *path) { return _rmdir(path); }
int unlink(const char *path) { return _unlink(path); }
int getpid(void) { return _getpid(); }
int getuid(void) { return 0; }
int geteuid(void) { return 0; }
int getgid(void) { return 0; }
int getegid(void) { return 0; }
int setenv(const char *name, const char *value, int overwrite) {
    if (!overwrite && getenv(name)) return 0;
    if (_putenv_s(name, value)) return -1;
    SetEnvironmentVariableA(name, value);
    return 0;
}
int unsetenv(const char *name) {
    if (_putenv_s(name, "")) return -1;
    SetEnvironmentVariableA(name, (const char *)0);
    return 0;
}
int putenv(char *string) {
    // msvcrt _putenv takes the same "name=value" form.
    extern int _putenv(const char *);
    return _putenv(string);
}
unsigned long long strtoull(const char *s, char **end, int base) {
    return _strtoui64(s, end, base);
}
long long strtoll(const char *s, char **end, int base) {
    return _strtoi64(s, end, base);
}
long long llabs(long long v) { return v < 0 ? -v : v; }
void _Exit(int code) { ExitProcess((unsigned int)code); }
// Winsock name aliases mingw headers map to inet_ntop/inet_pton.
extern const char *inet_ntop(int, const void *, char *, size_t);
extern int inet_pton(int, const char *, void *);
const char *InetNtopA(int family, const void *addr, char *buf,
                      size_t size) {
    return inet_ntop(family, addr, buf, size);
}
int InetPtonA(int family, const char *text, void *addr) {
    return inet_pton(family, text, addr);
}
// Interlocked* are compiler intrinsics on Windows; provide the
// documented semantics with atomic builtins.
long InterlockedIncrement(volatile long *p) {
    return __sync_add_and_fetch(p, 1);
}
long InterlockedDecrement(volatile long *p) {
    return __sync_sub_and_fetch(p, 1);
}
long InterlockedExchange(volatile long *p, long v) {
    return __sync_lock_test_and_set(p, v);
}
long InterlockedCompareExchange(volatile long *p, long exchange,
                                long comparand) {
    return __sync_val_compare_and_swap(p, comparand, exchange);
}
long InterlockedExchangeAdd(volatile long *p, long v) {
    return __sync_fetch_and_add(p, v);
}

int _fltused = 0;
