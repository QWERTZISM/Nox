// SPDX-License-Identifier: MIT
// Bundled libc cross-linking (0.88), Zig-inspired: the tree ships
// original target headers, symbol abilists (glibc versioned,
// musl, mingw .def, macOS .tbd) and crt startup sources under
// libc/. On first cross build the bridge generates stub import
// libraries into libc/cache/ (or $NIX_LIBC_CACHE / $TMPDIR when
// the install tree is read-only) using clang + ld.lld, cross-
// compiles the runtime seams from source against the bundled
// headers, and links with ld.lld directly. No SDK, sysroot or
// cross toolchain installation is required; clang and ld.lld on
// PATH (or $NIX_CLANG/$NIX_LLD) are the only external tools,
// replacing the cc/mingw/mac driver the legacy path needed.
// See libc/README.md for the evidence matrix and honest limits.
#ifndef _WIN32
#define _POSIX_C_SOURCE 200809L
#endif
#include "libc_link.h"
#include <errno.h>
#include <limits.h>
#include <stdarg.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#ifdef _WIN32
#include <direct.h>
#include <sys/stat.h>
#include <io.h>
#include <process.h>
#include <windows.h>
#ifndef PATH_MAX
#define PATH_MAX MAX_PATH
#endif
#else
#include <sys/stat.h>
#include <sys/types.h>
#include <sys/wait.h>
#include <unistd.h>
#endif

#define MAX_ARGS 96
#define MAX_SYMS 4096

static int run_tool(const char *tool, char *const args[]) {
#ifdef _WIN32
    intptr_t status = _spawnvp(_P_WAIT, tool, (const char *const *)args);
    if (status < 0) { perror(tool); return 1; }
    return status != 0;
#else
    pid_t pid = fork();
    if (pid == 0) {
        execvp(tool, args);
        fprintf(stderr, "bundled libc link: cannot run %s "
                "(install clang/ld.lld or set NIX_CLANG/NIX_LLD)\n", tool);
        _exit(127);
    }
    if (pid < 0) { perror("fork"); return 1; }
    int status;
    while (waitpid(pid, &status, 0) < 0) {
        if (errno != EINTR) return 1;
    }
    return !WIFEXITED(status) || WEXITSTATUS(status);
#endif
}

static int make_dir(const char *path) {
#ifdef _WIN32
    return _mkdir(path) == 0;
#else
    return mkdir(path, 0777) == 0;
#endif
}

static int dir_exists(const char *path) {
    struct stat st;
    return stat(path, &st) == 0 && S_ISDIR(st.st_mode);
}

static int file_exists(const char *path) {
    struct stat st;
    return stat(path, &st) == 0;
}

/* Item 28-G: see bridge.c cache_dir_trusted. A predictable
   /tmp/nix-libc-cache another user created first must not
   supply stub libraries/seam objects on stamp/mtime trust. */
static int cache_dir_trusted(const char *path) {
#ifdef _WIN32
    (void)path; return 1;
#else
    struct stat st;
    return stat(path, &st) == 0 && S_ISDIR(st.st_mode)
        && st.st_uid == geteuid() && !(st.st_mode & 0022);
#endif
}

static long file_mtime(const char *path) {
    struct stat st;
    return stat(path, &st) == 0 ? (long)st.st_mtime : 0;
}

// mkdir -p for a path whose parents may not exist.
static int make_dirs(char *path) {
    for (char *p = path + 1; *p; p++) {
        if (*p == '/') {
            *p = 0;
            if (!dir_exists(path) && !make_dir(path)) { *p = '/'; return 0; }
            *p = '/';
        }
    }
    return dir_exists(path) || make_dir(path);
}


// Bounded path join; returns 0 on truncation. Also keeps
// fortify format-truncation warnings out of the build.
static __attribute__((noinline)) int join_path(char *dst, size_t size, const char *a,
                     const char *b) {
    int written = snprintf(dst, size, "%s%s", a, b);
    return written >= 0 && (size_t)written < size;
}


static __attribute__((noinline)) int format_path(char *dst, size_t size, const char *format, ...) {
    va_list ap;
    va_start(ap, format);
    int written = vsnprintf(dst, size, format, ap);
    va_end(ap);
    return written >= 0 && (size_t)written < size;
}

typedef struct {
    const char *arch;       // x86_64 aarch64 armv7 riscv64 windows macos macos-arm64
    const char *triple;     // clang target triple
    const char *emulation;  // ld.lld -m value (ELF/MinGW)
    const char *family;     // glibc musl mingw macos
    const char *interp;     // ELF dynamic linker path
    const char *musl_arch;  // ld-musl-<arch> infix
    int glibc_floor[3];     // oldest glibc for this arch
} target_info;

static int parse_target(const char *triple, const char *flavor,
                        target_info *info) {
    memset(info, 0, sizeof(*info));
    int windows = strstr(triple, "windows") != NULL;
    int darwin = strstr(triple, "apple") != NULL;
    int musl = flavor && !strcmp(flavor, "musl");
    if (windows) {
        info->arch = "windows";
        info->triple = "x86_64-pc-windows-gnu";
        info->emulation = "i386pep";
        info->family = "mingw";
        return 1;
    }
    if (darwin) {
        int arm = strstr(triple, "arm64") != NULL;
        info->arch = arm ? "macos-arm64" : "macos";
        info->triple = arm ? "arm64-apple-darwin" : "x86_64-apple-darwin";
        info->family = "macos";
        return 1;
    }
    info->family = musl ? "musl" : "glibc";
    if (strstr(triple, "x86_64")) {
        info->arch = "x86_64";
        info->triple = musl ? "x86_64-unknown-linux-musl"
                            : "x86_64-unknown-linux-gnu";
        info->emulation = "elf_x86_64";
        info->interp = musl ? "/lib/ld-musl-x86_64.so.1"
                            : "/lib64/ld-linux-x86-64.so.2";
        info->musl_arch = "x86_64";
        info->glibc_floor[0] = 2; info->glibc_floor[1] = 2;
        info->glibc_floor[2] = 5;
    } else if (strstr(triple, "aarch64")) {
        info->arch = "aarch64";
        info->triple = musl ? "aarch64-unknown-linux-musl"
                            : "aarch64-unknown-linux-gnu";
        info->emulation = "aarch64elf";
        info->interp = musl ? "/lib/ld-musl-aarch64.so.1"
                            : "/lib/ld-linux-aarch64.so.1";
        info->musl_arch = "aarch64";
        info->glibc_floor[0] = 2; info->glibc_floor[1] = 17;
    } else if (strstr(triple, "armv7") || strstr(triple, "arm-")) {
        info->arch = "armv7";
        info->triple = musl ? "armv7-unknown-linux-musleabihf"
                            : "armv7-unknown-linux-gnueabihf";
        info->emulation = "armelf_linux_eabi";
        info->interp = musl ? "/lib/ld-musl-armhf.so.1"
                            : "/lib/ld-linux-armhf.so.3";
        info->musl_arch = "armhf";
        info->glibc_floor[0] = 2; info->glibc_floor[1] = 4;
    } else if (strstr(triple, "riscv64")) {
        info->arch = "riscv64";
        info->triple = musl ? "riscv64-unknown-linux-musl"
                            : "riscv64-unknown-linux-gnu";
        info->emulation = "elf64lriscv";
        info->interp = musl ? "/lib/ld-musl-riscv64.so.1"
                            : "/lib/ld-linux-riscv64-lp64d.so.1";
        info->musl_arch = "riscv64";
        info->glibc_floor[0] = 2; info->glibc_floor[1] = 27;
    } else {
        return 0;
    }
    return 1;
}

static const char *clang_tool(void) {
    const char *tool = getenv("NIX_CLANG");
    return tool ? tool : "clang";
}
static const char *lld_tool(void) {
    const char *tool = getenv("NIX_LLD");
    return tool ? tool : "ld.lld";
}

// ---- abilist parsing ------------------------------------------------
typedef struct {
    char lib[64];
    char symbol[128];
    char version[64];
    int data;
} abi_entry;

static int read_abilist(const char *path, abi_entry *entries, int max) {
    FILE *file = fopen(path, "r");
    if (!file) { perror(path); return -1; }
    char line[512];
    int count = 0;
    while (fgets(line, sizeof(line), file)) {
        if (line[0] == '#' || line[0] == '\n' || line[0] == 0) continue;
        char lib[64], symbol[128], version[64] = "-", extra[32] = "";
        int fields = sscanf(line, "%63s %127s %63s %31s",
                            lib, symbol, version, extra);
        if (fields < 2) continue;
        if (count >= max) {
            fprintf(stderr, "bundled libc: abilist %s too large\n", path);
            fclose(file);
            return -1;
        }
        abi_entry *entry = &entries[count++];
        strcpy(entry->lib, lib);
        strcpy(entry->symbol, symbol);
        strcpy(entry->version, fields >= 3 ? version : "-");
        entry->data = !strcmp(extra, "data") ||
                      !strcmp(version, "data");
        if (!strcmp(version, "data")) strcpy(entry->version, "-");
    }
    fclose(file);
    return count;
}

static void parse_version(const char *text, int version[3]) {
    version[0] = version[1] = version[2] = 0;
    sscanf(text, "%d.%d.%d", &version[0], &version[1], &version[2]);
}

static int version_cmp(const int a[3], const int b[3]) {
    for (int i = 0; i < 3; i++)
        if (a[i] != b[i]) return a[i] < b[i] ? -1 : 1;
    return 0;
}

// Effective version for a symbol: max(introduced, arch floor),
// formatted GLIBC_x.y[.z] (trailing .0 dropped, as glibc does).
static void effective_version(const abi_entry *entry,
                              const target_info *info,
                              char *out, size_t size) {
    int version[3];
    parse_version(entry->version, version);
    if (version_cmp(version, info->glibc_floor) < 0)
        memcpy(version, info->glibc_floor, sizeof(version));
    if (version[2])
        snprintf(out, size, "GLIBC_%d.%d.%d",
                 version[0], version[1], version[2]);
    else
        snprintf(out, size, "GLIBC_%d.%d", version[0], version[1]);
}

// ---- ELF stub generation --------------------------------------------
// One stub shared library per SONAME: every symbol is a tiny
// function returning -1 (data symbols are zeroed objects). The
// stub is link-time only; the real library satisfies the
// DT_NEEDED at runtime. Extra (non-libc) stubs double as
// labelled ENOSYS implementations for emulator tests.
static int write_stub_asm(const char *path, const abi_entry *entries,
                          int count, const char *lib,
                          const target_info *info) {
    FILE *file = fopen(path, "w");
    if (!file) { perror(path); return 1; }
    int arm = !strcmp(info->arch, "armv7");
    if (arm)  // hard-float ABI tag, else the loader rejects it
        fprintf(file, "    .eabi_attribute 28, 1\n");
    for (int i = 0; i < count; i++) {
        if (strcmp(entries[i].lib, lib)) continue;
        const char *symbol = entries[i].symbol;
        fprintf(file, "    .globl %s\n", symbol);
        if (entries[i].data) {
            fprintf(file, "    .type %s,%%object\n", symbol);
            fprintf(file, "    .data\n%s:\n    .space %d\n",
                    symbol, arm ? 4 : 8);
            fprintf(file, "    .size %s,%d\n", symbol, arm ? 4 : 8);
            fprintf(file, "    .text\n");
        } else {
            fprintf(file, "    .type %s,%%function\n", symbol);
            fprintf(file, "    .text\n%s:\n", symbol);
            if (!strcmp(info->arch, "x86_64"))
                fprintf(file, "    movq $-1, %%rax\n    ret\n");
            else if (!strcmp(info->arch, "aarch64"))
                fprintf(file, "    mov x0, #-1\n    ret\n");
            else if (arm)
                fprintf(file, "    mov r0, #-1\n    bx lr\n");
            else
                fprintf(file, "    li a0, -1\n    ret\n");
            fprintf(file, "    .size %s,.-%s\n", symbol, symbol);
        }
    }
    if (!arm)
        fprintf(file, "    .section .note.GNU-stack,\"\",@progbits\n");
    else
        fprintf(file, "    .section .note.GNU-stack,\"\",%%progbits\n");
    return fclose(file) != 0;
}

// Version script with a dependency chain over sorted unique
// version nodes (GLIBC_* or OPENSSL_*/ZLIB_*/XZ_* verbatim).
static int write_version_script(const char *path,
                                const abi_entry *entries, int count,
                                const char *lib,
                                const target_info *info, int glibc) {
    char versions[64][64];
    int version_count = 0;
    for (int i = 0; i < count; i++) {
        if (strcmp(entries[i].lib, lib)) continue;
        char version[64];
        if (glibc) effective_version(&entries[i], info, version,
                                     sizeof(version));
        else if (strcmp(entries[i].version, "-"))
            snprintf(version, sizeof(version), "%s", entries[i].version);
        else
            continue;
        int seen = 0;
        for (int j = 0; j < version_count; j++)
            if (!strcmp(versions[j], version)) seen = 1;
        if (!seen && version_count < 64)
            strcpy(versions[version_count++], version);
    }
    // Sort by numeric version when GLIBC_x.y, else lexically.
    for (int i = 0; i < version_count; i++)
        for (int j = i + 1; j < version_count; j++) {
            int swap;
            if (glibc) {
                int a[3], b[3];
                parse_version(versions[i] + 6, a);
                parse_version(versions[j] + 6, b);
                swap = version_cmp(a, b) > 0;
            } else {
                swap = strcmp(versions[i], versions[j]) > 0;
            }
            if (swap) {
                char tmp[64];
                strcpy(tmp, versions[i]);
                strcpy(versions[i], versions[j]);
                strcpy(versions[j], tmp);
            }
        }
    FILE *file = fopen(path, "w");
    if (!file) { perror(path); return 1; }
    for (int v = 0; v < version_count; v++) {
        fprintf(file, "%s {\n  global:\n", versions[v]);
        for (int i = 0; i < count; i++) {
            if (strcmp(entries[i].lib, lib)) continue;
            char version[64];
            if (glibc) effective_version(&entries[i], info, version,
                                         sizeof(version));
            else snprintf(version, sizeof(version), "%s",
                          entries[i].version);
            if (!strcmp(version, versions[v]))
                fprintf(file, "    %s;\n", entries[i].symbol);
        }
        if (v == 0) fprintf(file, "  local: *;\n");
        fprintf(file, "}%s;\n", v ? versions[v - 1] : "");
        if (v) {
            // Rewrite the dependency in proper form below by
            // emitting "} PREV;" -- handled by the fprintf above
            // only when v>0 appends the previous name; the space
            // is optional in version scripts.
        }
    }
    if (!version_count)
        fprintf(file, "{ global: *; };\n");
    return fclose(file) != 0;
}

static int build_elf_stub(const char *cache_lib, const char *soname,
                          const char *lib_key,
                          const abi_entry *entries, int count,
                          const target_info *info, int glibc) {
    char asm_path[PATH_MAX], obj_path[PATH_MAX], script_path[PATH_MAX];
    char out_path[PATH_MAX], target_arg[128];
    format_path(asm_path, sizeof(asm_path), "%s/%s.stub.s", cache_lib, soname);
    format_path(obj_path, sizeof(obj_path), "%s/%s.stub.o", cache_lib, soname);
    format_path(script_path, sizeof(script_path), "%s/%s.ver", cache_lib, soname);
    format_path(out_path, sizeof(out_path), "%s/%s", cache_lib, soname);
    snprintf(target_arg, sizeof(target_arg), "--target=%s", info->triple);
    if (write_stub_asm(asm_path, entries, count, lib_key, info)) return 1;
    if (write_version_script(script_path, entries, count, lib_key,
                             info, glibc))
        return 1;
    char *compile_args[] = {(char *)clang_tool(), target_arg,
                            "-nostdinc", "-Wno-unused-command-line-argument",
                            "-mfloat-abi=hard", "-mfpu=vfpv3-d16",
                            "-c", asm_path, "-o", obj_path,
                            NULL};
    if (run_tool(clang_tool(), compile_args)) return 1;
    char soname_arg[128], script_arg[PATH_MAX + 32];
    snprintf(soname_arg, sizeof(soname_arg), "-soname=%s", soname);
    snprintf(script_arg, sizeof(script_arg), "--version-script=%s",
             script_path);
    char *link_args[] = {(char *)lld_tool(), "-m",
                         (char *)info->emulation, "--shared",
                         soname_arg, script_arg, "-o", out_path,
                         obj_path, NULL};
    return run_tool(lld_tool(), link_args);
}

// ---- COFF import library generation ---------------------------------
// Short-import archive writer (documented COFF format), so the
// windows path needs no dlltool.
static void put_u16(unsigned char *p, unsigned value) {
    p[0] = (unsigned char)value;
    p[1] = (unsigned char)(value >> 8);
}
static void put_u32(unsigned char *p, unsigned long value) {
    p[0] = (unsigned char)value;
    p[1] = (unsigned char)(value >> 8);
    p[2] = (unsigned char)(value >> 16);
    p[3] = (unsigned char)(value >> 24);
}
static void put_u32be(unsigned char *p, unsigned long value) {
    p[0] = (unsigned char)(value >> 24);
    p[1] = (unsigned char)(value >> 16);
    p[2] = (unsigned char)(value >> 8);
    p[3] = (unsigned char)value;
}

static int write_ar_member(FILE *file, const unsigned char *data,
                           size_t size) {
    char header[61];
    memset(header, ' ', 60);
    memcpy(header, "/               ", 16);
    char field[32];
    snprintf(field, sizeof(field), "%-12d", 0);
    memcpy(header + 16, field, 12);
    snprintf(field, sizeof(field), "%-6d", 0);
    memcpy(header + 28, field, 6);
    memcpy(header + 34, field, 6);
    snprintf(field, sizeof(field), "%-8o", 0100644);
    memcpy(header + 40, field, 8);
    snprintf(field, sizeof(field), "%-10u", (unsigned)size);
    memcpy(header + 48, field, 10);
    header[58] = '`';
    header[59] = '\n';
    header[60] = 0;
    if (fwrite(header, 1, 60, file) != 60) return 1;
    if (size && fwrite(data, 1, size, file) != size) return 1;
    if (size % 2 && fputc('\n', file) == EOF) return 1;
    return 0;
}

static int build_import_lib(const char *def_path, const char *out_path) {
    FILE *def = fopen(def_path, "r");
    if (!def) { perror(def_path); return 1; }
    char dll[128] = "";
    static char symbols[MAX_SYMS][128];
    int count = 0;
    char line[512];
    int exports = 0;
    while (fgets(line, sizeof(line), def)) {
        char word[128], rest[128] = "";
        if (sscanf(line, "%127s %127s", word, rest) < 1) continue;
        if (!strcmp(word, "LIBRARY")) { strcpy(dll, rest); continue; }
        if (!strcmp(word, "EXPORTS")) { exports = 1; continue; }
        if (word[0] == ';' || !exports) continue;
        if (count < MAX_SYMS) strcpy(symbols[count++], word);
    }
    fclose(def);
    if (!dll[0] || !count) {
        fprintf(stderr, "bundled libc: bad .def %s\n", def_path);
        return 1;
    }
    // Import objects.
    size_t object_sizes[MAX_SYMS];
    size_t total_symbols = (size_t)count * 2;
    size_t strings = 0;
    for (int i = 0; i < count; i++) {
        object_sizes[i] = 20 + strlen(symbols[i]) + 1 + strlen(dll) + 1;
        strings += strlen(symbols[i]) + 1 + strlen(symbols[i]) + 7;
    }
    size_t first_size = 4 + 4 * total_symbols + strings;
    if (first_size % 2) first_size++;
    size_t second_size = 4 + 4 * (size_t)count + 4 +
                         2 * total_symbols + strings;
    if (second_size % 2) second_size++;
    size_t offset = 8 + 60 + first_size + 60 + second_size;
    size_t offsets[MAX_SYMS];
    for (int i = 0; i < count; i++) {
        offsets[i] = offset;
        offset += 60 + object_sizes[i] + (object_sizes[i] % 2);
    }
    FILE *file = fopen(out_path, "wb");
    if (!file) { perror(out_path); return 1; }
    int bad = fwrite("!<arch>\n", 1, 8, file) != 8;
    unsigned char *first = (unsigned char *)calloc(1, first_size);
    unsigned char *second = (unsigned char *)calloc(1, second_size);
    if (!first || !second) bad = 1;
    if (!bad) {
        put_u32be(first, (unsigned long)total_symbols);
        unsigned char *strings_at = first + 4 + 4 * total_symbols;
        for (int i = 0; i < count; i++) {
            put_u32be(first + 4 + 8 * i, (unsigned long)offsets[i]);
            put_u32be(first + 8 + 8 * i, (unsigned long)offsets[i]);
            size_t len = strlen(symbols[i]) + 1;
            memcpy(strings_at, symbols[i], len);
            strings_at += len;
            memcpy(strings_at, "__imp_", 6);
            memcpy(strings_at + 6, symbols[i], len);
            strings_at += len + 6;
        }
        put_u32(second, (unsigned long)count);
        for (int i = 0; i < count; i++)
            put_u32(second + 4 + 4 * i, (unsigned long)offsets[i]);
        unsigned char *at = second + 4 + 4 * count;
        put_u32(at, (unsigned long)total_symbols);
        at += 4;
        for (int i = 0; i < count; i++) {
            put_u16(at, (unsigned)(i + 1));
            put_u16(at + 2, (unsigned)(i + 1));
            at += 4;
        }
        for (int i = 0; i < count; i++) {
            size_t len = strlen(symbols[i]) + 1;
            memcpy(at, symbols[i], len);
            at += len;
            memcpy(at, "__imp_", 6);
            memcpy(at + 6, symbols[i], len);
            at += len + 6;
        }
        bad = write_ar_member(file, first, first_size) ||
              write_ar_member(file, second, second_size);
    }
    for (int i = 0; !bad && i < count; i++) {
        unsigned char object[20 + 256];
        memset(object, 0, sizeof(object));
        put_u16(object + 2, 0xFFFF);
        put_u16(object + 6, 0x8664);
        put_u32(object + 12,
                (unsigned long)(strlen(symbols[i]) + 1 + strlen(dll) + 1));
        put_u16(object + 18, (1 << 2) | 0);  // NAME, code
        memcpy(object + 20, symbols[i], strlen(symbols[i]) + 1);
        memcpy(object + 21 + strlen(symbols[i]), dll, strlen(dll) + 1);
        bad = write_ar_member(file, object, object_sizes[i]);
    }
    free(first);
    free(second);
    if (fclose(file)) bad = 1;
    return bad;
}

// ---- seam / crt compilation ------------------------------------------
static int compile_c(const char *root, const char *source,
                     const char *output, const target_info *info) {
    char include[PATH_MAX], std_include[PATH_MAX], target_arg[128];
    char include_arg[PATH_MAX + 4], std_arg[PATH_MAX + 4];
    join_path(include, sizeof(include), root, "/libc/include");
    join_path(std_include, sizeof(std_include), root, "/std");
    snprintf(target_arg, sizeof(target_arg), "--target=%s", info->triple);
    snprintf(include_arg, sizeof(include_arg), "-I%s", include);
    snprintf(std_arg, sizeof(std_arg), "-I%s", std_include);
    char *args[MAX_ARGS];
    int i = 0;
    args[i++] = (char *)clang_tool();
    args[i++] = target_arg;
    if (!strcmp(info->family, "macos"))
        args[i++] = "-mmacosx-version-min=13.0";
    if (!strcmp(info->family, "musl"))
        args[i++] = "-DNX_LIBC_MUSL=1";
    if (!strcmp(info->arch, "armv7")) {
        args[i++] = "-mfloat-abi=hard";
        args[i++] = "-mfpu=vfpv3-d16";
    }
    args[i++] = "-nostdinc";
    args[i++] = "-Wno-unused-command-line-argument";
    args[i++] = include_arg;
    args[i++] = std_arg;
    args[i++] = "-O2";
    args[i++] = "-std=c17";
    args[i++] = "-fno-stack-protector";
    /* Function/data sections so the ELF link can
       --gc-sections unreferenced seam groups and drop
       their libraries from DT_NEEDED (tranche D). */
    args[i++] = "-ffunction-sections";
    args[i++] = "-fdata-sections";
    args[i++] = "-w";  // seams are warning-checked natively
    args[i++] = "-c";
    args[i++] = (char *)source;
    args[i++] = "-o";
    args[i++] = (char *)output;
    args[i] = NULL;
    return run_tool(clang_tool(), args);
}

static int stale(const char *output, const char *source) {
    if (!file_exists(output)) return 1;
    return file_mtime(source) > file_mtime(output);
}

int nix_libc_link(const char *output, const char *object,
                  const char *triple, const char *flavor,
                  int threads, int tracked, int host, int nx_host,
                  const char *root, int lib_mask, int debug) {
    target_info info;
    if (!parse_target(triple, flavor, &info)) {
        fprintf(stderr, "bundled libc: unsupported target %s\n", triple);
        return 1;
    }
    // Validate flavor/target combinations.
    if (flavor && *flavor) {
        int ok = (!strcmp(flavor, "glibc") &&
                  !strcmp(info.family, "glibc")) ||
                 (!strcmp(flavor, "musl") &&
                  !strcmp(info.family, "musl")) ||
                 (!strcmp(flavor, "mingw") &&
                  !strcmp(info.family, "mingw")) ||
                 (!strcmp(flavor, "libsystem") &&
                  !strcmp(info.family, "macos"));
        if (!ok) {
            fprintf(stderr, "bundled libc: --libc %s does not apply "
                    "to target %s\n", flavor, triple);
            return 1;
        }
    }
    // Cache directory.
    char cache[PATH_MAX];
    const char *cache_env = getenv("NIX_LIBC_CACHE");
    if (cache_env && *cache_env) {
        format_path(cache, sizeof(cache), "%s/%s-%s", cache_env, info.family, info.arch);
    } else {
        format_path(cache, sizeof(cache), "%s/libc/cache/%s-%s", root, info.family, info.arch);
    }
    char cache_lib[PATH_MAX], cache_runtime[PATH_MAX];
    join_path(cache_lib, sizeof(cache_lib), cache, "/lib");
    join_path(cache_runtime, sizeof(cache_runtime), cache, "/runtime");
    char probe[PATH_MAX];
    snprintf(probe, sizeof(probe), "%s", cache_lib);
    if (!make_dirs(probe) || !cache_dir_trusted(cache)
            || !cache_dir_trusted(cache_lib)) {
        const char *tmp = getenv("TMPDIR");
#ifdef _WIN32
        if (!tmp || !*tmp) tmp = getenv("TEMP");
        if (!tmp || !*tmp) tmp = getenv("TMP");
#endif
        if (!tmp || !*tmp) tmp = "/tmp";
        format_path(cache, sizeof(cache), "%s/nix-libc-cache/%s-%s", tmp, info.family, info.arch);
        join_path(cache_lib, sizeof(cache_lib), cache, "/lib");
        join_path(cache_runtime, sizeof(cache_runtime), cache,
                  "/runtime");
        snprintf(probe, sizeof(probe), "%s", cache_lib);
        if (!make_dirs(probe) || !cache_dir_trusted(cache)
                || !cache_dir_trusted(cache_lib)) {
#ifndef _WIN32
            char private_root[PATH_MAX];
            if (!format_path(private_root, sizeof(private_root),
                             "%s/nix-libc-cache-XXXXXX", tmp)
                    || !mkdtemp(private_root)) {
                fprintf(stderr, "bundled libc: cannot create cache %s\n",
                        cache_lib);
                return 1;
            }
            format_path(cache, sizeof(cache), "%s/%s-%s",
                        private_root, info.family, info.arch);
            join_path(cache_lib, sizeof(cache_lib), cache, "/lib");
            join_path(cache_runtime, sizeof(cache_runtime), cache,
                      "/runtime");
            snprintf(probe, sizeof(probe), "%s", cache_lib);
            if (!make_dirs(probe)) {
                fprintf(stderr, "bundled libc: cannot create cache %s\n",
                        cache_lib);
                return 1;
            }
#else
            fprintf(stderr, "bundled libc: cannot create cache %s\n",
                    cache_lib);
            return 1;
#endif
        }
    }
    snprintf(probe, sizeof(probe), "%s", cache_runtime);
    make_dirs(probe);

    char path[PATH_MAX], path2[PATH_MAX];
    // Generate stubs when abilists are newer than the stamp.
    char stamp[PATH_MAX];
    join_path(stamp, sizeof(stamp), cache, "/.stamp");
    int regenerate = !file_exists(stamp);
    if (!regenerate) {
        // Cache format/flags version: bump when generation
        // changes so stale stubs/seams are rebuilt.
        FILE *existing = fopen(stamp, "r");
        char content[128] = "";
        if (existing) {
            if (!fgets(content, sizeof(content), existing))
                content[0] = 0;
            fclose(existing);
        }
        char wanted[128];
        snprintf(wanted, sizeof(wanted), "%s %s v4\n",
                 info.family, info.arch);
        if (strcmp(content, wanted)) regenerate = 1;
    }
    const char *abilists[] = {"glibc.txt", "musl.txt", "extra-linux.txt",
                              NULL};
    for (int i = 0; abilists[i] && !regenerate; i++) {
        format_path(path, sizeof(path), "%s/libc/abilists/%s", root, abilists[i]);
        if (file_mtime(path) > file_mtime(stamp)) regenerate = 1;
    }
    if (!strcmp(info.family, "mingw")) {
        const char *defs[] = {"msvcrt", "kernel32", "ws2_32", "bcrypt",
                              "advapi32", NULL};
        for (int i = 0; defs[i] && !regenerate; i++) {
            snprintf(path, sizeof(path), "%s/libc/abilists/mingw/%s.def",
                     root, defs[i]);
            if (file_mtime(path) > file_mtime(stamp)) regenerate = 1;
        }
    }

    static abi_entry entries[MAX_SYMS];
    if (regenerate && strcmp(info.family, "macos")) {
        if (!strcmp(info.family, "mingw")) {
            const char *defs[] = {"msvcrt", "kernel32", "ws2_32",
                                  "bcrypt", "advapi32", NULL};
            for (int i = 0; defs[i]; i++) {
                format_path(path, sizeof(path), "%s/libc/abilists/mingw/%s.def", root, defs[i]);
                format_path(path2, sizeof(path2), "%s/lib%s.a", cache_lib, defs[i]);
                if (build_import_lib(path, path2)) return 1;
            }
        } else {
            int glibc = !strcmp(info.family, "glibc");
            format_path(path, sizeof(path), "%s/libc/abilists/%s.txt", root, glibc ? "glibc" : "musl");
            int count = read_abilist(path, entries, MAX_SYMS);
            if (count < 0) return 1;
            if (glibc) {
                static const struct { const char *key, *soname; } libs[] = {
                    {"libc", "libc.so.6"}, {"libm", "libm.so.6"},
                    {"libpthread", "libpthread.so.0"},
                    {"libdl", "libdl.so.2"}, {"librt", "librt.so.1"},
                    {NULL, NULL}};
                for (int i = 0; libs[i].key; i++)
                    if (build_elf_stub(cache_lib, libs[i].soname,
                                       libs[i].key, entries, count,
                                       &info, 1))
                        return 1;
            } else {
                char soname[128];
                snprintf(soname, sizeof(soname), "libc.musl-%s.so.1",
                         info.musl_arch);
                if (build_elf_stub(cache_lib, soname, "libc", entries,
                                   count, &info, 0))
                    return 1;
            }
            // Non-libc stub libraries (TLS/sqlite/compression).
            format_path(path, sizeof(path), "%s/libc/abilists/extra-linux.txt", root);
            count = read_abilist(path, entries, MAX_SYMS);
            if (count < 0) return 1;
            static const char *extra[] = {
                "libssl.so.3", "libcrypto.so.3", "libsqlite3.so.0",
                "libz.so.1", "libbz2.so.1.0", "liblzma.so.5", NULL};
            for (int i = 0; extra[i]; i++) {
                if (build_elf_stub(cache_lib, extra[i], extra[i],
                                   entries, count, &info, 0))
                    return 1;
                // Runtime copies for emulator tests: ENOSYS
                // implementations, kept apart from the libc
                // stubs so LD_LIBRARY_PATH cannot shadow libc.
                char from[PATH_MAX], to[PATH_MAX];
                format_path(from, sizeof(from), "%s/%s", cache_lib, extra[i]);
                format_path(to, sizeof(to), "%s/%s", cache_runtime, extra[i]);
                FILE *in = fopen(from, "rb");
                FILE *out = in ? fopen(to, "wb") : NULL;
                if (in && out) {
                    char buffer[8192];
                    size_t read;
                    while ((read = fread(buffer, 1, sizeof(buffer),
                                         in)) > 0)
                        fwrite(buffer, 1, read, out);
                }
                if (in) fclose(in);
                if (out) fclose(out);
            }
        }
        FILE *stamp_file = fopen(stamp, "w");
        if (stamp_file) {
            fprintf(stamp_file, "%s %s v4\n", info.family,
                    info.arch);
            fclose(stamp_file);
        }
    }

    // Compile crt + seams (cached by mtime).
    char objects[MAX_ARGS][PATH_MAX];
    int object_count = 0;
    struct { const char *source; const char *name; int needed; }
    units[] = {
        {NULL, "crt-start.o", 0},
        {NULL, "crt-support.o", 0},
        {"std/threads.c", "seam-threads.o", threads},
        {"std/audit.c", "seam-audit.o", tracked},
        {"std/host.c", "seam-host.o", host},
        {"std/nx_host.c", "seam-nx-host.o", nx_host},
        {NULL, NULL, 0}};
    if (!strcmp(info.family, "mingw")) {
        units[0].source = "libc/crt/crt-windows.c";
        units[0].needed = 1;
        units[1].needed = 0;
    } else if (!strcmp(info.family, "macos")) {
        // dyld enters at _main (LC_MAIN); ld64.lld provides
        // ___dso_handle. No crt object needed.
        units[0].needed = 0;
        units[1].needed = 0;
    } else {
        static char start_source[128];
        snprintf(start_source, sizeof(start_source),
                 "libc/crt/start-%s.S", info.arch);
        units[0].source = start_source;
        units[0].needed = 1;
        units[1].source = "libc/crt/support-linux.c";
        units[1].needed = 1;
    }
    for (int i = 0; units[i].name; i++) {
        if (!units[i].needed) continue;
        char source[PATH_MAX], out[PATH_MAX];
        format_path(source, sizeof(source), "%s/%s", root, units[i].source);
        format_path(out, sizeof(out), "%s/%s", cache, units[i].name);
        if ((stale(out, source) ||
             file_mtime(stamp) > file_mtime(out)) &&
            compile_c(root, source, out, &info))
            return 1;
        strcpy(objects[object_count++], out);
    }
    if (!strcmp(info.arch, "armv7")) {
        char source[PATH_MAX], out[PATH_MAX];
        snprintf(source, sizeof(source), "%s/libc/crt/support-armv7.c",
                 root);
        join_path(out, sizeof(out), cache, "/crt-armv7.o");
        if ((stale(out, source) ||
             file_mtime(stamp) > file_mtime(out)) &&
            compile_c(root, source, out, &info))
            return 1;
        strcpy(objects[object_count++], out);
    }

    // Link with ld.lld directly.
    char *args[MAX_ARGS];
    int i = 0;
    char lib_dir_arg[PATH_MAX + 4];
    snprintf(lib_dir_arg, sizeof(lib_dir_arg), "-L%s", cache_lib);
    args[i++] = (char *)lld_tool();
    if (!strcmp(info.family, "macos")) {
        args[i++] = "-flavor";
        args[i++] = "darwin";
        args[i++] = "-arch";
        args[i++] = !strcmp(info.arch, "macos-arm64") ? "arm64"
                                                      : "x86_64";
        // Weak panic-task hooks (extern_weak in the runtime):
        // Mach-O needs them named as allowed-undefined.
        args[i++] = "-U";
        args[i++] = "_nx2_panic_task_id";
        args[i++] = "-U";
        args[i++] = "_nx2_panic_task_name";
        args[i++] = "-platform_version";
        args[i++] = "macos";
        args[i++] = "13.0";
        args[i++] = "13.0";
        args[i++] = "-o";
        args[i++] = (char *)output;
        args[i++] = (char *)object;
        for (int j = 0; j < object_count; j++) args[i++] = objects[j];
        static char tbd[4][PATH_MAX];
        snprintf(tbd[0], sizeof(tbd[0]),
                 "%s/libc/abilists/macos/libSystem.tbd", root);
        args[i++] = tbd[0];
        if (nx_host) {
            /* Mach-O objects give lib_mask=63 (all), so
               this keeps the previous set there. */
            if (lib_mask & 4) {
                snprintf(tbd[1], sizeof(tbd[1]),
                         "%s/libc/abilists/macos/libsqlite3.tbd",
                         root);
                args[i++] = tbd[1];
            }
            if (lib_mask & 8) {
                snprintf(tbd[2], sizeof(tbd[2]),
                         "%s/libc/abilists/macos/libz.tbd",
                         root);
                args[i++] = tbd[2];
            }
            if (lib_mask & 16) {
                snprintf(tbd[3], sizeof(tbd[3]),
                         "%s/libc/abilists/macos/libbz2.tbd",
                         root);
                args[i++] = tbd[3];
            }
        }
        args[i] = NULL;
        return run_tool(lld_tool(), args);
    }
    args[i++] = "-m";
    args[i++] = (char *)info.emulation;
    if (!strcmp(info.family, "mingw")) {
        args[i++] = "--subsystem";
        args[i++] = "console";
        args[i++] = "-e";
        args[i++] = "mainCRTStartup";
        args[i++] = "--no-undefined";
        if (!debug) args[i++] = "-s";
        args[i++] = "-o";
        args[i++] = (char *)output;
        for (int j = 0; j < object_count; j++) args[i++] = objects[j];
        args[i++] = (char *)object;
        args[i++] = lib_dir_arg;
        args[i++] = "-lmsvcrt";
        args[i++] = "-lkernel32";
        args[i++] = "-lws2_32";
        args[i++] = "-lbcrypt";
        args[i++] = "-ladvapi32";
        args[i] = NULL;
        return run_tool(lld_tool(), args);
    }
    // ELF (glibc/musl). --gc-sections drops unreferenced
    // seam groups; only referenced seam libraries are
    // passed at all (lib_mask), and --as-needed drops
    // unused libc-family stubs from DT_NEEDED.
    args[i++] = "--dynamic-linker";
    args[i++] = (char *)info.interp;
    args[i++] = "--no-undefined";
    args[i++] = "--gc-sections";
    args[i++] = "--as-needed";
    args[i++] = "--build-id=none";
    /* Same size trim as the native link (bridge.c): no DWARF
       in a default build, panic backtraces use the embedded
       symbol table; -g keeps .symtab/DWARF. noseparate-code
       merges the R/RX segments (see bridge.c). */
    if (!debug) {
        args[i++] = "-s";
        args[i++] = "-z";
        args[i++] = "noseparate-code";
    }
    args[i++] = "-o";
    args[i++] = (char *)output;
    for (int j = 0; j < object_count; j++) args[i++] = objects[j];
    args[i++] = (char *)object;
    static char stub_paths[12][PATH_MAX];
    int stub_count = 0;
    if (!strcmp(info.family, "glibc")) {
        static const char *sonames[] = {
            "libc.so.6", "libm.so.6", "libpthread.so.0",
            "libdl.so.2", "librt.so.1", NULL};
        for (int j = 0; sonames[j]; j++) {
            format_path(stub_paths[stub_count], sizeof(stub_paths[0]),
                     "%s/%s", cache_lib, sonames[j]);
            args[i++] = stub_paths[stub_count++];
        }
    } else {
        format_path(stub_paths[stub_count], sizeof(stub_paths[0]),
                 "%s/libc.musl-%s.so.1", cache_lib, info.musl_arch);
        args[i++] = stub_paths[stub_count++];
    }
    if (host || nx_host) {
        static const struct { const char *soname; int bit; }
        extra[] = {
            {"libssl.so.3", 1}, {"libcrypto.so.3", 2},
            {"libsqlite3.so.0", 4}, {"libz.so.1", 8},
            {"libbz2.so.1.0", 16}, {"liblzma.so.5", 32},
            {NULL, 0}};
        for (int j = 0; extra[j].soname; j++) {
            if (!(lib_mask & extra[j].bit)) continue;
            format_path(stub_paths[stub_count],
                        sizeof(stub_paths[0]),
                        "%s/%s", cache_lib, extra[j].soname);
            args[i++] = stub_paths[stub_count++];
        }
    }
    args[i] = NULL;
    return run_tool(lld_tool(), args);
}
