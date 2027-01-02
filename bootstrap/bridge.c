// The Nox driver owns the CLI, diagnostics, module graph and IR generation.
// Keep the platform interface limited to collecting IR, LLVM and linking.
//
// Host portability (P2 item 4): the bridge itself is host code. Linux and
// macOS share the POSIX path (macOS differs only in executable-path
// lookup); Windows uses Win32 equivalents behind _WIN32.
//
// Bundled libc linking (0.88): cross builds (and --libc
// glibc|musl|mingw|libsystem) link through bootstrap/libc_link.c
// against the bundled headers/abilists/crt under libc/, with
// runtime seams cross-compiled from source; no SDK/sysroot or
// cross driver is needed. The legacy system-driver path remains
// for native x86_64 Linux builds (parity), --libc system, and
// explicit NIX_WINDOWS_CC / NIX_MACOS_CC overrides; plain
// native x86-64 Linux executables first try the direct
// ld.bfd link below (byte-identical output, cc fallback).
#ifndef _WIN32
#define _POSIX_C_SOURCE 200809L
#endif
#include "../src/backend.h"
#include "libc_link.h"
#include <errno.h>
#include <limits.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#ifdef _WIN32
#include <direct.h>
#include <io.h>
#include <process.h>
#include <sys/stat.h>
#include <windows.h>
#ifndef PATH_MAX
#define PATH_MAX MAX_PATH
#endif
#else
#include <dirent.h>
#include <dlfcn.h>
#include <fcntl.h>
#include <sys/stat.h>
#include <sys/wait.h>
#include <unistd.h>
#ifdef __APPLE__
#include <mach-o/dyld.h>
#endif
#endif
static char *data,*temporary,*object,*link_script,*script_arg;
static size_t used,capacity;
static void cleanup(void){
    if(temporary)remove(temporary);
    if(object)remove(object);
    if(link_script)remove(link_script);
    free(data);free(temporary);free(object);
    free(link_script);free(script_arg);
}
/* Backend identity for --version and cache keys: the shared LLVM
   library actually loaded, which a driver binary hash cannot cover.
   This is a backend use, so it loads libLLVM (lazily, see
   src/backend.c); --version therefore still reports the real
   loaded version, while check/ast/tir/ir/cfg never load it. */
int bridge_backend(void){
    return nix_backend_version();
}
/* Host target code for the frontend default (item 24):
   0 x86_64 Linux, 1 macOS x86_64, 2 macOS arm64,
   3 Windows x86_64, 4 aarch64 Linux, 5 ARMv7 Linux. */
int bridge_host_target(void){
#if defined(__APPLE__) && defined(__arm64__)
    return 2;
#elif defined(__APPLE__)
    return 1;
#elif defined(_WIN32)
    return 3;
#elif defined(__aarch64__)
    return 4;
#elif defined(__linux__) && defined(__arm__) && defined(__ARM_PCS_VFP)
    return 5;
#else
    return 0;
#endif
}
/* IR accumulation grows dynamically (doubling realloc);
   there is no fixed size cap. A large program -- e.g. the
   OurBit bot, whose IR passes 16 MiB -- must build as long
   as memory allows. Failure here means genuine OOM (or a
   size_t overflow, checked below), never an arbitrary
   budget. */
int bridge_append(const char *line){
    size_t n=strlen(line);
    if(n>SIZE_MAX-used-2)return 1;
    size_t need=used+n+2;
    if(!capacity){
        /* First IR line: the frontend only appends in
           build/obj/lib/asm modes (check returns before
           writing, ir streams, tir/ast/cfg never emit),
           so the backend will be needed. Start the
           libLLVM preload here as a second chance for
           hosts where the backend constructor could not
           inspect argv; on glibc/Darwin it is already
           running and this is a no-op. */
        nix_backend_preload();
        if(atexit(cleanup))return 1;
    }
    if(need>capacity){
        /* Start at 64 KiB: hello-world IR is ~2 KiB and a
           std-importing program's is hundreds of KiB to
           MiB (compiler.nx: 7.1 MiB), so 4 KiB meant a
           realloc-copy ladder on every real compile,
           while 256 KiB would cross glibc's mmap
           threshold and pay mmap/munmap on small
           programs. Doubling from here keeps total copy
           work linear in the final IR size. */
        size_t next=capacity?capacity:65536;
        while(next<need){
            if(next>SIZE_MAX/2){next=need;break;}
            next*=2;
        }
        char *p=realloc(data,next);
        if(!p)return 1;
        data=p;capacity=next;
    }
    memcpy(data+used,line,n);used+=n;data[used++]='\n';data[used]=0;
    return 0;
}
static char *scratch(const char *path){
    char *file=malloc(strlen(path)+32);
    if(!file)return NULL;
    sprintf(file,"%s%s.tmp.XXXXXX",path[0]=='/'?"":"./",path);
#ifdef _WIN32
    if(_mktemp_s(file,strlen(file)+1)){perror(path);free(file);return NULL;}
    FILE *f=fopen(file,"wb");
    if(!f){perror(path);free(file);return NULL;}
    fclose(f);
#else
    int fd=mkstemp(file);
    if(fd<0){
        /* Output directory may be read-only (installed tree,
           mounted image): fall back to TMPDIR//tmp. The
           scratch object is only a linker input, so living
           on another filesystem is fine (item 24). */
        const char *tmpdir=getenv("TMPDIR");
        if(!tmpdir||!*tmpdir)tmpdir="/tmp";
        free(file);
        file=malloc(strlen(tmpdir)+32);
        if(!file)return NULL;
        sprintf(file,"%s/nix-scratch.XXXXXX",tmpdir);
        fd=mkstemp(file);
        if(fd<0){perror(path);free(file);return NULL;}
    }
    close(fd);
#endif
    return file;
}
static int exe_path(char *path){
#ifdef _WIN32
    DWORD n=GetModuleFileNameA(NULL,path,PATH_MAX);
    return n>0 && n<PATH_MAX;
#elif defined(__APPLE__)
    uint32_t size=PATH_MAX;
    if(_NSGetExecutablePath(path,&size)!=0)return 0;
    /* _NSGetExecutablePath may return a symlinked or
       relative spelling; canonicalise so runtime objects
       are found beside the real driver (item 24). */
    char resolved[PATH_MAX];
    if(realpath(path,resolved))strcpy(path,resolved);
    return 1;
#else
    ssize_t n=readlink("/proc/self/exe",path,PATH_MAX);
    if(n<=0 || n>=PATH_MAX)return 0;
    path[n]=0;
    return 1;
#endif
}
static int runtime_path(char *path,const char *name){
    if(!exe_path(path))return 0;
    char *base=strrchr(path,'/');
#ifdef _WIN32
    char *back=strrchr(path,'\\');
    if(back && (!base || back>base))base=back;
#endif
    if(!base || (size_t)(base-path)+strlen(name)>=PATH_MAX)return 0;
    strcpy(base,name);
#ifdef _WIN32
    if(_access(path,4)){perror(path);return 0;}
#else
    if(access(path,R_OK)){perror(path);return 0;}
#endif
    return 1;
}
static int run_linker(const char *cc,char *const args[]){
#ifdef _WIN32
    intptr_t status=_spawnvp(_P_WAIT,cc,(const char *const *)args);
    if(status<0){perror(cc);return 1;}
    return status!=0;
#else
    pid_t pid=fork();
    if(pid==0){
        execvp(cc,args);
        perror(cc);_exit(127);
    }
    if(pid<0){perror("fork");return 1;}
    int status;
    while(waitpid(pid,&status,0)<0){if(errno!=EINTR)return 1;}
    return !WIFEXITED(status)||WEXITSTATUS(status);
#endif
}
/* DT_NEEDED split (tranche D): only link the seam
   libraries the program actually references. The seam
   objects are built with -ffunction-sections and linked
   with --gc-sections, so unreferenced seam code (TLS,
   sqlite, compression) is dropped; but GNU ld decides
   DT_NEEDED before section GC, so passing every -l flag
   kept libssl/libcrypto/libsqlite3/libz/libbz2/liblzma
   in DT_NEEDED even for a program that only maps a file,
   paying their load/relocation RSS at startup. Instead,
   scan the generated program object's undefined symbols
   and pass only the libraries those symbols need. Seam
   entry points are prefix-separated by library (verified
   in std/nx_host/: nx2_ssl_/nx2_x509_/nx2_ec_ are the
   only OpenSSL users, nx2_sqlite_/nx2_zlib_/nx2_bz2_/
   nx2_lzma_ likewise, and no other nx2_ entry point calls
   into them); direct user externs to library symbols are
   mapped by their usual prefixes too. If the object is
   not a parseable ELF (Mach-O/PE native links), the mask
   is ALL and the previous link line is used unchanged.
   Brotli/zstd/argon2 (0.122 P6) follow the same mask on
   the native Linux link; their seam references are weak
   and no bundled-libc stub/abilist exists for them, so
   bundled/cross links ignore the new bits and the seam
   fails closed with err 38 at runtime instead of failing
   the link. macOS/Windows seam stubs are -ENOSYS and
   their link lines below are unchanged. */
enum {
    LIB_SSL = 1, LIB_CRYPTO = 2, LIB_SQLITE = 4,
    LIB_Z = 8, LIB_BZ2 = 16, LIB_LZMA = 32,
    LIB_BROTLI = 64, LIB_ZSTD = 128, LIB_ARGON2 = 256,
    /* LIB_MATH is only read by the direct native link below
       (skip libm when no math symbol is referenced); the
       bundled link ignores it and always passes its libm
       stub. LIB_ALL includes it so an unparseable object
       keeps libm. */
    LIB_MATH = 512,
    LIB_ALL = 1023
};
/* libm entry points, base names: float/long-double variants
   (sinf, sinl) and the historical __*_finite spellings are
   matched by suffix/prefix below, and libmvec vector names
   (_ZGV...) by prefix. A name missed here is not a silent
   failure: the direct link fails and bridge_finish retries
   through the cc driver with -lm, exactly as before. */
static int is_math_symbol(const char *name) {
    static const char *const base[] = {
        "acos", "acosh", "asin", "asinh", "atan", "atan2",
        "atanh", "cbrt", "ceil", "copysign", "cos", "cosh",
        "drem", "erf", "erfc", "exp", "exp10", "exp2",
        "expm1", "fabs", "fdim", "floor", "fma", "fmax",
        "fmin", "fmod", "frexp", "gamma", "hypot", "ilogb",
        "j0", "j1", "jn", "ldexp", "lgamma", "lgamma_r",
        "llrint", "llround", "log", "log10", "log1p",
        "log2", "logb", "lrint", "lround", "modf", "nan",
        "nearbyint", "nextafter", "nexttoward", "pow",
        "remainder", "remquo", "rint", "round", "scalb",
        "scalbln", "scalbn", "significand", "sin", "sincos",
        "sinh", "sqrt", "tan", "tanh", "tgamma", "trunc",
        "y0", "y1", "yn",
        /* Complex math and classification helpers. */
        "cabs", "cacos", "cacosh", "carg", "casin",
        "casinh", "catan", "catanh", "ccos", "ccosh",
        "cexp", "clog", "clog10", "conj", "cpow", "cproj",
        "creal", "csin", "csinh", "csqrt", "ctan", "ctanh",
        "canonicalize", "finite", "fpclassify", "isinf",
        "isnan", "roundeven", "signbit", NULL
    };
    if (!strncmp(name, "_ZGV", 4)) return 1;
    if (!strncmp(name, "__", 2)) name += 2;
    size_t n = strlen(name);
    if (n > 7 && !strcmp(name + n - 7, "_finite")) n -= 7;
    for (int i = 0; base[i]; i++)
        if (strlen(base[i]) == n &&
                !strncmp(name, base[i], n))
            return 1;
    /* Float/long-double variant (sinf, sinl); tried only
       after the exact name so ceil/floor-style bases that
       end in f/l still match above. */
    if (n > 1 && (name[n - 1] == 'f' || name[n - 1] == 'l')) {
        n--;
        for (int i = 0; base[i]; i++)
            if (strlen(base[i]) == n &&
                    !strncmp(name, base[i], n))
                return 1;
    }
    return 0;
}
static int lib_mask_for_symbol(const char *name) {
    static const struct { const char *prefix; int mask; }
    table[] = {
        {"nx2_ssl_", LIB_SSL | LIB_CRYPTO},
        {"nx2_x509_", LIB_SSL | LIB_CRYPTO},
        {"nx2_ec_", LIB_SSL | LIB_CRYPTO},
        {"nx2_sqlite_", LIB_SQLITE},
        {"nx2_zlib_", LIB_Z},
        {"nx2_inflate_", LIB_Z},
        {"nx2_deflate_", LIB_Z},
        {"nx2_bz2_", LIB_BZ2},
        {"nx2_lzma_", LIB_LZMA},
        {"nx2_brotli_", LIB_BROTLI},
        {"nx2_zstd_", LIB_ZSTD},
        {"nx2_argon2", LIB_ARGON2},
        {"SSL_", LIB_SSL | LIB_CRYPTO},
        {"TLS_", LIB_SSL | LIB_CRYPTO},
        {"EVP_", LIB_CRYPTO}, {"X509", LIB_CRYPTO},
        {"ASN1_", LIB_CRYPTO}, {"BIO_", LIB_CRYPTO},
        {"BN_", LIB_CRYPTO}, {"PEM_", LIB_CRYPTO},
        {"RAND_", LIB_CRYPTO}, {"CRYPTO_", LIB_CRYPTO},
        {"ERR_", LIB_CRYPTO}, {"OBJ_", LIB_CRYPTO},
        {"ECDSA_", LIB_CRYPTO}, {"EC_KEY", LIB_CRYPTO},
        {"GENERAL_NAME_", LIB_CRYPTO},
        {"OPENSSL_", LIB_CRYPTO}, {"PKCS", LIB_CRYPTO},
        {"HMAC", LIB_CRYPTO},
        {"sqlite3_", LIB_SQLITE},
        {"BZ2_", LIB_BZ2},
        {"lzma_", LIB_LZMA},
        {"Brotli", LIB_BROTLI},
        {"ZSTD_", LIB_ZSTD},
        {"argon2", LIB_ARGON2},
        {"deflate", LIB_Z}, {"inflate", LIB_Z},
        {"compress", LIB_Z}, {"uncompress", LIB_Z},
        {"crc32", LIB_Z}, {"gz", LIB_Z},
        {"zlibVersion", LIB_Z}, {"zError", LIB_Z},
        {NULL, 0}
    };
    if (!strcmp(name, "nx_sha") ||
            !strcmp(name, "nx_file_sha"))
        return LIB_CRYPTO;
    if (is_math_symbol(name)) return LIB_MATH;
    for (int i = 0; table[i].prefix; i++) {
        size_t n = strlen(table[i].prefix);
        if (!strncmp(name, table[i].prefix, n))
            return table[i].mask;
    }
    return 0;
}
static unsigned long long elf_read(const unsigned char *p,
                                   int size, int big) {
    unsigned long long value = 0;
    if (big) {
        for (int i = 0; i < size; i++)
            value = (value << 8) | p[i];
    } else {
        for (int i = size - 1; i >= 0; i--)
            value = (value << 8) | p[i];
    }
    return value;
}
/* Visit each undefined symbol of an ELF object; the
   callback returns nonzero to stop early. Returns 1
   when the object parsed as ELF, 0 otherwise. */
typedef int (*elf_undef_cb)(const char *name, void *ctx);
static int elf_scan_undefined(const char *path,
                              elf_undef_cb cb, void *ctx) {
    FILE *f = fopen(path, "rb");
    if (!f) return 0;
    fseek(f, 0, SEEK_END);
    long size = ftell(f);
    fseek(f, 0, SEEK_SET);
    if (size <= 0 || size > 256L * 1024 * 1024) {
        fclose(f); return 0;
    }
    unsigned char *data = malloc((size_t)size);
    if (!data) { fclose(f); return 0; }
    if (fread(data, 1, (size_t)size, f) != (size_t)size) {
        free(data); fclose(f); return 0;
    }
    fclose(f);
    int parsed = 0;
    if (size < 64 || memcmp(data, "\177ELF", 4)) goto done;
    int is64 = data[4] == 2;
    int big = data[5] == 2;
    if (data[4] != 1 && !is64) goto done;
    unsigned long long shoff = elf_read(
        data + (is64 ? 40 : 32), is64 ? 8 : 4, big);
    int shentsize = (int)elf_read(
        data + (is64 ? 58 : 46), 2, big);
    int shnum = (int)elf_read(data + (is64 ? 60 : 48), 2, big);
    if (!shoff || shentsize < (is64 ? 64 : 40) || !shnum)
        goto done;
    if (shoff + (unsigned long long)shnum * shentsize >
            (unsigned long long)size)
        goto done;
    parsed = 1;
    for (int s = 0; s < shnum; s++) {
        const unsigned char *sh = data + shoff +
            (unsigned long long)s * shentsize;
        unsigned long long type = elf_read(sh + 4, 4, big);
        if (type != 2) continue; /* SHT_SYMTAB */
        unsigned long long off = elf_read(
            sh + (is64 ? 24 : 16), is64 ? 8 : 4, big);
        unsigned long long bytes = elf_read(
            sh + (is64 ? 32 : 20), is64 ? 8 : 4, big);
        unsigned long long link = elf_read(
            sh + (is64 ? 40 : 24), 4, big);
        unsigned long long entsize = elf_read(
            sh + (is64 ? 56 : 36), is64 ? 8 : 4, big);
        if (!entsize || link >= (unsigned long long)shnum)
            continue;
        const unsigned char *strsh = data + shoff +
            link * shentsize;
        unsigned long long stroff = elf_read(
            strsh + (is64 ? 24 : 16), is64 ? 8 : 4, big);
        unsigned long long strbytes = elf_read(
            strsh + (is64 ? 32 : 20), is64 ? 8 : 4, big);
        if (off + bytes > (unsigned long long)size ||
                stroff + strbytes > (unsigned long long)size)
            continue;
        for (unsigned long long at = off;
                at + entsize <= off + bytes; at += entsize) {
            const unsigned char *sym = data + at;
            unsigned long long name_at =
                elf_read(sym, 4, big);
            unsigned long long shndx = elf_read(
                sym + (is64 ? 6 : 14), 2, big);
            if (shndx != 0 || !name_at ||
                    name_at >= strbytes)
                continue;
            const char *name =
                (const char *)data + stroff + name_at;
            if (!memchr(name, 0,
                    (size_t)(strbytes - name_at)))
                continue;
            if (cb(name, ctx)) goto done;
        }
    }
done:
    free(data);
    return parsed;
}
static int elf_mask_cb(const char *name, void *ctx) {
    *(int *)ctx |= lib_mask_for_symbol(name);
    return 0;
}
/* Undefined-symbol library mask for an ELF object, or
   LIB_ALL when the object cannot be parsed as ELF. */
static int elf_lib_mask(const char *path) {
    int mask = 0;
    return elf_scan_undefined(path, elf_mask_cb, &mask)
        ? mask : LIB_ALL;
}
/* Direct native link fast path: see
   bridge_direct_link.inc (included, same TU). */
#include "bridge_direct_link.inc"

/* wasm32 link (item 16 core): the program object (LLVM
   wasm32-wasip1) plus std/wasm_runtime.c cross-compiled with
   clang --target=wasm32 -nostdlib, linked by wasm-ld into one
   WASI preview1 command module exporting _start and memory.
   The runtime object is cached like the bundled-libc seams
   (libc/cache/wasm32-wasip1, $NIX_WASM_CACHE override, TMPDIR
   fallback for a read-only install tree) and rebuilt when the
   source is newer. -Os, not the seams' -O2: measured hello
   7,531 B at -Os vs 11,281 B at -O2 (the printf/float
   formatter dominates), no semantics change. Host/tier-2/
   threads seam objects are native code and are not linked:
   a program that really references nx_/nx2_/thread symbols
   fails here with wasm-ld naming the undefined symbols.
   -g keeps the name section (and DWARF); otherwise the module
   is stripped. The 1 MiB stack is inside linear memory. */
static long wasm_mtime(const char *path){
    struct stat st;
    return stat(path,&st)==0?(long)st.st_mtime:0;
}
static int wasm_make_dirs(char *path){
    for(char *p=path+1;*p;p++){
        if(*p=='/'){
            *p=0;
#ifdef _WIN32
            _mkdir(path);
#else
            mkdir(path,0777);
#endif
            *p='/';
        }
    }
#ifdef _WIN32
    _mkdir(path);
#else
    mkdir(path,0777);
#endif
    struct stat st;
    return stat(path,&st)==0;
}
/* Item 28-G: a cache directory another user created first
   (predictable /tmp/nix-wasm-cache) or made group/world
   writable must never supply a runtime object that is then
   linked into the victim's module on mtime trust alone.
   Trusted = real directory owned by the effective user and
   not group/world writable. Windows ACLs are not modelled
   here (labelled, native smoke owed). */
static int cache_dir_trusted(const char *path){
#ifdef _WIN32
    (void)path;return 1;
#else
    struct stat st;
    return stat(path,&st)==0 && S_ISDIR(st.st_mode)
        && st.st_uid==geteuid() && !(st.st_mode&0022);
#endif
}
static int cache_file_trusted(const char *path){
#ifdef _WIN32
    (void)path;return 1;
#else
    struct stat st;
    return stat(path,&st)==0 && S_ISREG(st.st_mode)
        && st.st_uid==geteuid() && !(st.st_mode&0022);
#endif
}
static int wasm_link(const char *path,const char *triple,int opt,
                     int threads,int tracked,int host,int nx_host,
                     const char *cpu,int race,int debug){
    if(race){
        fprintf(stderr,"--race is not available for the wasm32 target (no TSan runtime)\n");
        return 1;
    }
    char root[PATH_MAX];
    if(!exe_path(root))return 1;
    char *base=strrchr(root,'/');
#ifdef _WIN32
    char *back=strrchr(root,'\\');
    if(back && (!base || back>base))base=back;
#endif
    if(!base)return 1;
    *base=0;
    char source[PATH_MAX];
    if(snprintf(source,sizeof(source),"%s/std/wasm_runtime.c",root)
            >=(int)sizeof(source))return 1;
#ifdef _WIN32
    if(_access(source,4)){
#else
    if(access(source,R_OK)){
#endif
        fprintf(stderr,"wasm32 runtime source not found: %s\n",source);
        return 1;
    }
    char cache[PATH_MAX];
    const char *cache_env=getenv("NIX_WASM_CACHE");
    if(cache_env && *cache_env){
        if(snprintf(cache,sizeof(cache),"%s",cache_env)
                >=(int)sizeof(cache))return 1;
    }else if(snprintf(cache,sizeof(cache),
            "%s/libc/cache/wasm32-wasip1",root)>=(int)sizeof(cache))
        return 1;
    if(!wasm_make_dirs(cache) || !cache_dir_trusted(cache)){
        const char *tmp=getenv("TMPDIR");
        if(!tmp || !*tmp)tmp=getenv("TEMP");
        if(!tmp || !*tmp)tmp="/tmp";
        if(snprintf(cache,sizeof(cache),"%s/nix-wasm-cache",tmp)
                >=(int)sizeof(cache) || !wasm_make_dirs(cache)
                || !cache_dir_trusted(cache)){
#ifndef _WIN32
            /* Untrusted predictable cache: use a fresh
               private directory instead of failing or, worse,
               trusting another user's object. */
            if(snprintf(cache,sizeof(cache),
                        "%s/nix-wasm-cache-XXXXXX",tmp)
                    >=(int)sizeof(cache) || !mkdtemp(cache)){
                fprintf(stderr,"wasm32: cannot create runtime cache %s\n",
                        cache);
                return 1;
            }
#else
            fprintf(stderr,"wasm32: cannot create runtime cache %s\n",
                    cache);
            return 1;
#endif
        }
    }
    char runtime[PATH_MAX];
    if(snprintf(runtime,sizeof(runtime),"%s/wasm_runtime%s.o",
            cache,debug?"_g":"")>=(int)sizeof(runtime))return 1;
    if(!wasm_mtime(runtime) || !cache_file_trusted(runtime) ||
            wasm_mtime(source)>wasm_mtime(runtime)){
        char *fresh=scratch(runtime);
        if(!fresh)return 1;
        const char *clang=getenv("NIX_CLANG");
        if(!clang || !*clang)clang="clang";
        char *args[20]={(char *)clang};
        int i=1;
        args[i++]="--target=wasm32";
        args[i++]="-nostdlib";
        args[i++]="-Os";
        args[i++]="-fno-builtin";
        args[i++]="-ffunction-sections";
        args[i++]="-fdata-sections";
        args[i++]="-std=c17";
        args[i++]="-w"; /* warning-checked in tree, like seams */
        if(debug)args[i++]="-g";
        args[i++]="-c";args[i++]=source;
        args[i++]="-o";args[i++]=fresh;
        args[i]=NULL;
        if(run_linker(clang,args)){
            fprintf(stderr,"wasm32 build requires clang on PATH "
                    "(or NIX_CLANG) to compile std/wasm_runtime.c\n");
            remove(fresh);free(fresh);
            return 1;
        }
        remove(runtime);
        if(rename(fresh,runtime)){
            /* A parallel build may have published first. */
            remove(fresh);
            if(!wasm_mtime(runtime)){
                fprintf(stderr,"wasm32: cannot publish runtime "
                        "object %s\n",runtime);
                free(fresh);
                return 1;
            }
        }
        free(fresh);
    }
    object=scratch(path);if(!object)return 1;
    generate(data,triple,object,1,opt,NX_EXE,cpu);
    const char *ld=getenv("NIX_WASM_LD");
    if(!ld || !*ld)ld="wasm-ld";
    char *args[16]={(char *)ld};
    int i=1;
    args[i++]="--entry=_start";
    args[i++]="--export=_start";
    args[i++]="--export-memory";
    args[i++]="--gc-sections";
    args[i++]="-z";args[i++]="stack-size=1048576";
    if(!debug)args[i++]="--strip-all";
    args[i++]=object;
    args[i++]=runtime;
    args[i++]="-o";args[i++]=temporary;
    args[i]=NULL;
    if(run_linker(ld,args)){
        if(threads || tracked || host || nx_host)
            fprintf(stderr,"wasm32: host/tier-2/threads seam "
                    "symbols are not available in the WASI "
                    "runtime; the undefined symbols above name "
                    "the missing services\n");
        fprintf(stderr,"wasm32 build requires wasm-ld on PATH "
                "(or NIX_WASM_LD)\n");
        return 1;
    }
    return 0;
}
#include "tiny_backend.inc"
/* kind: 0=asm, 1=obj, 2=link executable. threads/tracked/host/nx_host
   select the runtime objects linked into executables. nx_host is the
   stdlib tier 2 seam (std/nx_host.o: sockets/OpenSSL/sqlite/zlib). */
int bridge_finish(const char *path,const char *triple,int kind,int opt,int threads,int tracked,int host,int nx_host,const char *cpu,const char *libc,int race,int debug){
    if(!data || !*path || !(temporary=scratch(path)))return 1;
    if(tiny_finish_check(triple,kind,cpu,race))return 1;
    int wasm_exe=kind==2 && strstr(triple,"wasm32")!=NULL;
    if(wasm_exe){
        if(wasm_link(path,triple,opt,threads,tracked,host,
                nx_host,cpu,race,debug))return 1;
        goto publish;
    }
    if(kind==2){
        int windows_target=strstr(triple,"windows")!=NULL;
        int darwin_target=strstr(triple,"apple")!=NULL;
        int linux_x86=strstr(triple,"x86_64")!=NULL && !windows_target && !darwin_target;
        int bundled=0;
        if(libc && *libc && strcmp(libc,"system"))bundled=1;
        else if(libc && !strcmp(libc,"system"))bundled=0;
        else if(windows_target && getenv("NIX_WINDOWS_CC"))bundled=0;
        else if(darwin_target && getenv("NIX_MACOS_CC"))bundled=0;
        else if(!strstr(triple,"musl") &&
                ((linux_x86 && bridge_host_target()==0) ||
                 (bridge_host_target()==4 && strstr(triple,"aarch64-") == triple) ||
                 (bridge_host_target()==5 && strstr(triple,"armv7-") == triple)))bundled=0;
        else bundled=1;
        if(bundled && race){
            fprintf(stderr,"--race requires the native/system link (bundled libc link has no TSan runtime)\n");
            return 1;
        }
        if(bundled){
            char root[PATH_MAX];
            if(!exe_path(root))return 1;
            char *base=strrchr(root,'/');
#ifdef _WIN32
            char *back=strrchr(root,'\\');
            if(back && (!base || back>base))base=back;
#endif
            if(!base)return 1;
            *base=0;
            object=scratch(path);if(!object)return 1;
            generate(data,triple,object,1,opt,(race?NX_RACE:0)|NX_EXE,cpu);
            if(nix_libc_link(temporary,object,triple,libc,threads,tracked,host,nx_host,root,elf_lib_mask(object),debug))return 1;
        }else{
        int windows=strstr(triple,"windows")!=NULL;
        int darwin=strstr(triple,"apple")!=NULL;
        const char *cc="cc";
        if(windows){
            cc=getenv("NIX_WINDOWS_CC");
            if(!cc)cc="x86_64-w64-mingw32-gcc";  // --libc system
        }else if(darwin){
            cc=getenv("NIX_MACOS_CC");
            if(!cc){
                fprintf(stderr,"macOS --libc system link requires NIX_MACOS_CC (a clang driver with an Apple SDK); bundled libSystem stub is the default\n");
                return 1;
            }
        }
        /* Runtime objects are host-built: cross-linking them is
           rejected, but a native host matching the target may link
           them (0.74: previously rejected even on a Mac/Windows
           host building for itself). */
        int native_host=0;
#ifdef __APPLE__
        /* Runtime objects are built for the driver's own
           architecture: an arm64 driver must not link them
           into an x86_64 target or vice versa (item 24). */
#if defined(__arm64__)
        native_host=darwin && strstr(triple,"arm64")!=NULL;
#else
        native_host=darwin && strstr(triple,"x86_64")!=NULL;
#endif
#endif
#ifdef _WIN32
        native_host=windows;
#endif
        if((windows||darwin) && !native_host && (threads||tracked||host||nx_host)){
            fprintf(stderr,"runtime objects (threads/audit/host) are host objects; cross-link them from source for %s\n",triple);
            return 1;
        }
        char runtime[PATH_MAX],audit[PATH_MAX],services[PATH_MAX],nxhost[PATH_MAX];
        if(threads && !runtime_path(runtime,"/std/threads.o"))return 1;
        if(tracked && !runtime_path(audit,"/std/audit.o"))return 1;
        if(host && !runtime_path(services,"/std/host.o")){fprintf(stderr,"run make nx-tools to enable host services\n");return 1;}
        if(nx_host && !runtime_path(nxhost,"/std/nx_host.o")){fprintf(stderr,"run make std/nx_host.o to enable stdlib tier 2 host services\n");return 1;}
        object=scratch(path);if(!object)return 1;
        generate(data,triple,object,1,opt,(race?NX_RACE:0)|NX_EXE,cpu);
        /* One undefined-symbol scan, shared by the direct
           link's libm decision and the cc link's library
           selection below (previously scanned twice when
           the direct link fell through). */
        int object_lib_mask=(!windows && !darwin && !race)
            ? elf_lib_mask(object) : LIB_ALL;
#if !defined(_WIN32) && !defined(__APPLE__)
        /* Opt in only on the native Linux system-link path. DT_RELR
           requires a modern linker and a compatible deployment loader. */
        int pack_relative=0;
#if defined(__linux__) && defined(__x86_64__) && defined(__GLIBC__)
        const char *relr=getenv("NOX_PACK_RELOCS");
        pack_relative=linux_x86 && !strstr(triple,"musl") && !race &&
                      !debug && relr && !strcmp(relr,"1");
#endif
        /* Direct ld fast path (see direct_link); any
           failure falls through to the cc link below. */
        if(linux_x86 && !race && !debug && !threads &&
                !tracked && !host && !nx_host &&
                !direct_link(object,temporary,
                    (object_lib_mask & LIB_MATH) != 0, pack_relative))
            goto linked;
#endif
        char *args[44]={(char *)cc};
        int i=1;
        if(darwin){
            /* Pin the architecture: on an Apple-silicon Mac
               cc defaults to arm64 even for an x86_64 object
               (and vice versa under Rosetta). */
            args[i++]="-arch";
            args[i++]=strstr(triple,"arm64")?"arm64":"x86_64";
        }
        /* --as-needed must precede the objects/libraries it
           applies to: placed after them (the old position)
           GNU ld kept every DT_NEEDED, so even an async-only
           program loaded libssl/libsqlite3/liblzma and paid
           their BIND_NOW relocation page touches at startup
           (~1.5 MiB RSS). Before the object, unreferenced
           seam libraries can be dropped. Gc'd seam
           references still keep a DT_NEEDED in practice
           (ld decides need before section GC), so the
           -l flags themselves are now selected from the
           program object's undefined symbols below. */
        if(!windows && !darwin && !race)
            args[i++]="-Wl,--as-needed";
        args[i++]="-x";args[i++]="none";args[i++]=object;
        if(threads)args[i++]=runtime;
        if(tracked)args[i++]=audit;
        /* Per-target link libraries (0.74): macOS host uses
           CommonCrypto (no -lcrypto), nx_host SSL/lzma are labelled
           ENOSYS there (no -lssl/-llzma); Windows nx_host needs
           Winsock, host needs BCrypt. */
        /* Only the seam libraries the program references
           (see elf_lib_mask); non-ELF native links keep
           the full set. */
        /* --race disables --gc-sections below, so the whole
           seam object is retained and needs every library;
           the symbol mask is only valid with GC on. */
        int lib_mask=object_lib_mask;
        if(host){args[i++]=services;
            if(windows)args[i++]="-lbcrypt";
            else if(!darwin && (lib_mask & LIB_CRYPTO))
                args[i++]="-lcrypto";}
        if(nx_host){args[i++]=nxhost;
            if(windows){args[i++]="-lws2_32";}
            else if(darwin){args[i++]="-lsqlite3";args[i++]="-lz";args[i++]="-lbz2";}
            else{
                if(lib_mask & LIB_SSL)args[i++]="-lssl";
                if(lib_mask & LIB_CRYPTO)args[i++]="-lcrypto";
                if(lib_mask & LIB_SQLITE)args[i++]="-lsqlite3";
                /* Some system libcrypto builds need explicit zlib at link time. */
                if(lib_mask & (LIB_Z | LIB_CRYPTO))args[i++]="-lz";
                if(lib_mask & LIB_BZ2)args[i++]="-lbz2";
                if(lib_mask & LIB_LZMA)args[i++]="-llzma";
                /* The brotli/zstd/argon2 seam references
                   are weak (so bundled links fail closed
                   with err 38), and GNU ld --as-needed
                   does not keep a library for a weak
                   reference alone; scope --no-as-needed
                   to just these libraries. */
                /* Argon2 is dlopened by the seam, never
                   DT_NEEDED (Phase 1, N37): absence must
                   fail closed with err 38 at runtime, not
                   as a loader failure before main. */
                if(lib_mask & (LIB_BROTLI|LIB_ZSTD)){
                    args[i++]="-Wl,--no-as-needed";
                    if(lib_mask & LIB_BROTLI){
                        args[i++]="-lbrotlienc";
                        args[i++]="-lbrotlidec";
                    }
                    if(lib_mask & LIB_ZSTD)
                        args[i++]="-lzstd";
                    args[i++]="-Wl,--as-needed";
                }
            }}
        if(race){args[i++]="-fsanitize=thread";args[i++]="-g";
#ifdef __APPLE__
            args[i++]="-no_pie"; /* Apple ld spelling */
#else
            args[i++]="-no-pie";
#endif
        }
        /* Lazy linking (0.113): seam objects are built with
           -ffunction-sections/-fdata-sections; --gc-sections
           drops unreferenced seam groups (profiler tables,
           TLS, sqlite, compression) and --as-needed then drops
           their libraries from DT_NEEDED. Linux ELF only;
           macOS/Windows linkers keep the previous behaviour. */
        if(!windows && !darwin && !race){
            args[i++]="-Wl,--gc-sections";
            /* Size trim (0.122 tranche C): a default build
               carries no DWARF, so .symtab/.strtab (2-4 KiB on
               small programs) and the build-id note are dead
               weight; the panic runtime symbolizes backtraces
               from its embedded @nix.panic.symbols table, not
               the symbol table. -g keeps both (ld -s would
               drop the DWARF too), and --race keeps symbols
               for TSan reports. -z noseparate-code merges the
               R and RX load segments, removing a page of
               alignment padding that otherwise floors every
               small program at ~14 KiB regardless of content;
               PIE, RELRO and the non-executable stack are
               retained and no segment is writable+executable,
               at the cost of headers/.rodata sharing the
               executable segment. */
            if(!debug){
                args[i++]="-s";
                args[i++]="-Wl,--build-id=none";
                args[i++]="-Wl,-z,noseparate-code";
#if !defined(_WIN32) && !defined(__APPLE__)
                if(pack_relative)args[i++]="-Wl,-z,pack-relative-relocs";
#endif
            }
        }
        /* Generated-code section (formal campaign B2): the
           backend puts executable functions in
           .text.nixgen.<name> sections; group them into one
           .nixgen output section so async preemption can
           read the generated-code range from the section
           headers, which survive -s and -O2 internalization
           (mini_* symtab names do neither). --gc-sections
           still drops unreferenced input sections first, so
           the cost is one section header (~72 bytes) and
           only when the nx_host seam is linked. The
           supplementary-script INSERT form is accepted by
           both GNU ld and ld.lld. Bundled-libc links do not
           get the script: their seam build has no
           preemption handler (bundled headers), labelled. */
        if(nx_host && !windows && !darwin){
            link_script=scratch(path);
            if(!link_script)return 1;
            FILE *script=fopen(link_script,"wb");
            if(!script){perror(link_script);return 1;}
            fputs("SECTIONS { .nixgen : { *(.text.nixgen.*) } }"
                  " INSERT AFTER .text;\n",script);
            if(fclose(script)){perror(link_script);return 1;}
            script_arg=malloc(strlen(link_script)+16);
            if(!script_arg)return 1;
            sprintf(script_arg,"-Wl,--script=%s",link_script);
            args[i++]=script_arg;
        }
        if(threads || tracked || nx_host || race)args[i++]="-pthread";
        args[i++]="-lm";args[i++]="-o";args[i++]=temporary;args[i]=NULL;
        if(run_linker(cc,args))return 1;
#if !defined(_WIN32) && !defined(__APPLE__)
        linked:;
#endif
        }
    }else generate(data,triple,temporary,kind,opt,race?NX_RACE:0,cpu);
    publish:;
    if(wasm_exe){
        /* A wasm rebuild replaces the previous module (the
           demo build.sh rm workaround is gone): the scratch
           file sits in the output directory, so rename is an
           atomic replace of the old output, never a partial
           write. Other outputs keep the no-clobber publish
           below. */
#ifdef _WIN32
        if(!MoveFileExA(temporary,path,MOVEFILE_REPLACE_EXISTING)){
            perror(path);return 1;
        }
#else
        if(rename(temporary,path)){perror(path);return 1;}
#endif
        free(temporary);temporary=NULL;
        return 0;
    }
    // Atomic no-clobber publication in the output directory.
#ifdef _WIN32
    if(!MoveFileA(temporary,path)){perror(path);return 1;}
    free(temporary);temporary=NULL;
#else
    if(link(temporary,path)){perror(path);return 1;}
#endif
    return 0;
}
#ifdef IR_OBJECT_MAIN
/* Standalone IR-to-object tool (recovery path): trusted LLVM IR in,
   x86-64 object out. Formerly bootstrap/ir_object.c (P2 item 1). */
int main(int argc,char **argv){
    if(argc==3&&!strcmp(argv[1],"--batch"))
        return generate_batch(argv[2]);
    if(argc!=3){fprintf(stderr,"usage: ir-object input.ll output.o\n");return 2;}
    /* Sole purpose is backend work: overlap the libLLVM
       load with reading the input IR. */
    nix_backend_preload();
    FILE *f=fopen(argv[1],"rb");
    if(!f){perror(argv[1]);return 1;}
    /* Dynamic read, no fixed cap: recovery IR for a large
       program exceeds any small budget just like the
       driver's accumulated IR does. */
    size_t cap=1u<<20,n=0;
    char *data=malloc(cap+1);
    if(!data){fclose(f);return 1;}
    for(;;){
        if(n==cap){
            if(cap>SIZE_MAX/2){free(data);fclose(f);return 1;}
            char *p=realloc(data,cap*2+1);
            if(!p){free(data);fclose(f);return 1;}
            data=p;cap*=2;
        }
        size_t got=fread(data+n,1,cap-n,f);
        n+=got;
        if(got==0)break;
    }
    int bad=ferror(f)||memchr(data,0,n);
    fclose(f);
    if(bad){free(data);return 1;}
    data[n]=0;
    generate(data,"x86_64-unknown-linux-gnu",argv[2],1,2,0,NULL);
    free(data);return 0;
}
#endif
