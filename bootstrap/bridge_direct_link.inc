// SPDX-License-Identifier: MIT
// Direct native Linux link fast path, included by bridge.c
// (split out in item 24 to keep bridge.c under the 1,200-line
// structure cap; same translation unit, no interface change).
/* Direct native link (0.122 compile-time tranche): the
   native Linux x86-64 link used to spawn cc, which spawns
   collect2, which spawns ld -- two process layers and gcc's
   spec processing (~7 ms of a ~118 ms median cold compile
   on the bench VM, where the reference compiler links
   in-process) to produce a fixed ld command line. For the
   plain case (no runtime seam objects, no --race, no -g)
   that command line is reproduced here exactly -- same
   crt files, libgcc/libgcc_s placement, --as-needed,
   --gc-sections, strip and segment flags -- and ld.bfd is
   exec'd directly; the output is byte-identical to the cc
   path on the bench system. libm is passed only when the
   object references a math symbol (elf_lib_mask), which
   saves ld parsing the libm linker script and libmvec for
   the common no-math program; --as-needed already kept it
   out of DT_NEEDED, so the binary is unchanged.
   Anything unexpected -- crt/libgcc files not found in the
   usual distro locations, ld.bfd missing, a symbol the
   math table missed, a link error of any kind -- falls
   back to the unchanged cc path below, whose diagnostics
   are the ones shown (the direct attempt's stderr is
   discarded). NIX_LINKER=cc disables the fast path.
   Seam/race/debug links keep the cc path: their extra
   objects and libraries are not reproduced here. */
#if !defined(_WIN32) && !defined(__APPLE__)
static int join_ok(char *out, size_t cap, const char *dir,
                   const char *name) {
    if (snprintf(out, cap, "%s/%s", dir, name) >= (int)cap)
        return 0;
    return access(out, R_OK) == 0;
}
static int find_crt_dir(char *out, size_t cap) {
    static const char *const dirs[] = {
        "/usr/lib/x86_64-linux-gnu", "/lib/x86_64-linux-gnu",
        "/usr/lib64", "/usr/lib", "/lib64", "/lib", NULL
    };
    static const char *const need[] = {
        "Scrt1.o", "crti.o", "crtn.o", "libc.so", "libm.so",
        NULL
    };
    char probe[PATH_MAX];
    for (int i = 0; dirs[i]; i++) {
        int ok = 1;
        for (int j = 0; need[j] && ok; j++)
            ok = join_ok(probe, sizeof(probe), dirs[i],
                         need[j]);
        if (ok && snprintf(out, cap, "%s", dirs[i]) < (int)cap)
            return 1;
    }
    return 0;
}
/* /usr/lib/gcc/<triplet>/<version> holding crtbeginS.o,
   crtendS.o and libgcc.a. The lexicographically greatest
   matching path wins so the choice is deterministic when
   several gcc versions are installed. */
static int find_gcc_dir(char *out, size_t cap) {
    DIR *top = opendir("/usr/lib/gcc");
    if (!top) return 0;
    char best[PATH_MAX] = "";
    struct dirent *triplet;
    while ((triplet = readdir(top)) != NULL) {
        if (!strstr(triplet->d_name, "x86_64")) continue;
        char dir[PATH_MAX];
        if (snprintf(dir, sizeof(dir), "/usr/lib/gcc/%s",
                     triplet->d_name) >= (int)sizeof(dir))
            continue;
        DIR *sub = opendir(dir);
        if (!sub) continue;
        struct dirent *version;
        while ((version = readdir(sub)) != NULL) {
            if (version->d_name[0] == '.') continue;
            char cand[PATH_MAX], probe[PATH_MAX];
            if (snprintf(cand, sizeof(cand), "%s/%s", dir,
                         version->d_name) >= (int)sizeof(cand))
                continue;
            if (join_ok(probe, sizeof(probe), cand,
                        "crtbeginS.o") &&
                    join_ok(probe, sizeof(probe), cand,
                            "crtendS.o") &&
                    join_ok(probe, sizeof(probe), cand,
                            "libgcc.a") &&
                    strcmp(cand, best) > 0)
                snprintf(best, sizeof(best), "%s", cand);
        }
        closedir(sub);
    }
    closedir(top);
    if (!best[0] ||
            snprintf(out, cap, "%s", best) >= (int)cap)
        return 0;
    return 1;
}
#include <spawn.h>
extern char **environ;
static int run_linker_quiet(const char *tool, char *const args[]) {
    /* Avoid copying the LLVM process page tables to launch ld.bfd.
       Any setup or spawn failure leaves the normal cc fallback intact. */
    posix_spawn_file_actions_t actions;
    if (posix_spawn_file_actions_init(&actions)) return 1;
    pid_t pid;
    int rc = posix_spawn_file_actions_addopen(&actions, STDERR_FILENO,
                                              "/dev/null", O_WRONLY, 0);
    if (!rc) rc = posix_spawnp(&pid, tool, &actions, NULL, args, environ);
    posix_spawn_file_actions_destroy(&actions);
    if (rc) return 1;
    int status;
    while (waitpid(pid, &status, 0) < 0) {
        if (errno != EINTR) return 1;
    }
    return !WIFEXITED(status) || WEXITSTATUS(status);
}
/* Does an ar archive define any symbol the object leaves
   undefined? Reads only the archive index member (the
   "/" or "/SYM64/" first member: a few KiB for libgcc.a,
   not the whole 3 MiB archive ld would scan). Returns
   1 yes, 0 no, -1 when either file cannot be parsed. */
struct archive_names {
    const char **slots;
    size_t mask;
    int found;
};
static unsigned archive_hash(const char *name) {
    unsigned h = 2166136261u;
    while (*name) {
        h ^= (unsigned char)*name++;
        h *= 16777619u;
    }
    return h;
}
static int archive_cb(const char *name, void *ctx) {
    struct archive_names *set = ctx;
    size_t at = archive_hash(name) & set->mask;
    while (set->slots[at]) {
        if (!strcmp(set->slots[at], name)) {
            set->found = 1;
            return 1;
        }
        at = (at + 1) & set->mask;
    }
    return 0;
}
static int archive_defines_any(const char *object,
                               const char *archive) {
    FILE *f = fopen(archive, "rb");
    if (!f) return -1;
    unsigned char header[68];
    if (fread(header, 1, sizeof(header), f) !=
            sizeof(header) ||
            memcmp(header, "!<arch>\n", 8)) {
        fclose(f); return -1;
    }
    char size_text[11];
    memcpy(size_text, header + 8 + 48, 10);
    size_text[10] = 0;
    long size = strtol(size_text, NULL, 10);
    int sym64 = !memcmp(header + 8, "/SYM64/ ", 8);
    if ((header[8] != '/' || header[9] != ' ') && !sym64) {
        fclose(f); return -1;
    }
    if (size <= 0 || size > 64L * 1024 * 1024) {
        fclose(f); return -1;
    }
    unsigned char *index = malloc((size_t)size);
    if (!index) { fclose(f); return -1; }
    if (fread(index, 1, (size_t)size, f) != (size_t)size) {
        free(index); fclose(f); return -1;
    }
    fclose(f);
    /* Index: big-endian count, that many big-endian
       offsets (4 or 8 bytes), then NUL-separated names. */
    unsigned long long count = 0;
    int count_bytes = sym64 ? 8 : 4;
    if (size < count_bytes) { free(index); return -1; }
    for (int i = 0; i < count_bytes; i++)
        count = (count << 8) | index[i];
    unsigned long long names_at = (unsigned long long)
        count_bytes + count * (unsigned)count_bytes;
    if (count > 1000000 || names_at >= (unsigned long long)size) {
        free(index); return -1;
    }
    char *names = (char *)index + names_at;
    size_t names_len = (size_t)size - (size_t)names_at;
    names[names_len - 1] = 0;
    size_t slots = 1024;
    while (slots < (size_t)count * 2) slots *= 2;
    const char **table = calloc(slots, sizeof(char *));
    if (!table) { free(index); return -1; }
    struct archive_names set = {table, slots - 1, 0};
    for (size_t at = 0; at < names_len; ) {
        const char *name = names + at;
        size_t len = strlen(name);
        if (len) {
            size_t slot = archive_hash(name) & set.mask;
            while (table[slot]) slot = (slot + 1) & set.mask;
            table[slot] = name;
        }
        at += len + 1;
    }
    int parsed = elf_scan_undefined(object, archive_cb,
                                    &set);
    int found = set.found;
    free(table);
    free(index);
    return parsed ? found : -1;
}
/* Returns 0 when the direct link produced the output. */
static int direct_link(const char *object, const char *output,
                       int need_math, int pack_relative) {
    const char *choice = getenv("NIX_LINKER");
    if (choice && !strcmp(choice, "cc")) return 1;
    char crt[PATH_MAX], gcc[PATH_MAX], gcc_s[PATH_MAX];
    static const char *const gcc_s_dirs[] = {
        "/lib/x86_64-linux-gnu", "/usr/lib/x86_64-linux-gnu",
        "/usr/lib64", "/usr/lib", "/lib64", "/lib", NULL
    };
    int have_gcc_s = 0;
    for (int i = 0; gcc_s_dirs[i] && !have_gcc_s; i++)
        have_gcc_s = join_ok(gcc_s, sizeof(gcc_s),
                             gcc_s_dirs[i], "libgcc_s.so.1");
    if (!have_gcc_s || access("/lib64/ld-linux-x86-64.so.2",
                              R_OK) ||
            !find_crt_dir(crt, sizeof(crt)) ||
            !find_gcc_dir(gcc, sizeof(gcc)))
        return 1;
    char scrt1[PATH_MAX], crti[PATH_MAX], crtn[PATH_MAX];
    char crtbegin[PATH_MAX], crtend[PATH_MAX];
    char libc[PATH_MAX], libm[PATH_MAX], libgcc[PATH_MAX];
    if (!join_ok(scrt1, sizeof(scrt1), crt, "Scrt1.o") ||
            !join_ok(crti, sizeof(crti), crt, "crti.o") ||
            !join_ok(crtn, sizeof(crtn), crt, "crtn.o") ||
            !join_ok(libc, sizeof(libc), crt, "libc.so") ||
            !join_ok(libm, sizeof(libm), crt, "libm.so") ||
            !join_ok(crtbegin, sizeof(crtbegin), gcc,
                     "crtbeginS.o") ||
            !join_ok(crtend, sizeof(crtend), gcc,
                     "crtendS.o") ||
            !join_ok(libgcc, sizeof(libgcc), gcc, "libgcc.a"))
        return 1;
    /* Minimal link first: the full line makes ld scan
       libgcc.a (3 MiB archive, twice) and the libc.so /
       libm.so linker scripts (libc_nonshared.a,
       libmvec, ld-linux) even for a hello-world whose
       only undefined symbol is puts; that scan was
       roughly half the link CPU. When no undefined
       symbol is defined by libgcc.a or libc_nonshared.a
       (archive index check above, weak references
       included, so no archive member would be pulled
       and no atexit-style nonshared wrapper is in play),
       linking the object directly against the libc.so.6
       / libm.so.6 SONAMEs produces a byte-identical
       binary: libgcc_s, libmvec and ld-linux only enter
       DT_NEEDED through --as-needed for symbols the
       minimal line either resolves the same way or
       fails on, and any failure falls through to the
       full line below, then to cc. */
    {
        char libc6[PATH_MAX], libm6[PATH_MAX];
        char nonshared[PATH_MAX];
        if (join_ok(libc6, sizeof(libc6), crt,
                    "libc.so.6") &&
                (!need_math ||
                 join_ok(libm6, sizeof(libm6), crt,
                         "libm.so.6")) &&
                join_ok(nonshared, sizeof(nonshared), crt,
                        "libc_nonshared.a") &&
                archive_defines_any(object, libgcc) == 0 &&
                archive_defines_any(object, nonshared) == 0) {
            char *margs[36] = {(char *)"ld.bfd"};
            int j = 1;
            margs[j++] = "--eh-frame-hdr";
            margs[j++] = "-m"; margs[j++] = "elf_x86_64";
            margs[j++] = "--hash-style=gnu";
            margs[j++] = "--as-needed";
            margs[j++] = "--dynamic-linker";
            margs[j++] = "/lib64/ld-linux-x86-64.so.2";
            margs[j++] = "-pie";
            margs[j++] = "-z"; margs[j++] = "now";
            margs[j++] = "-z"; margs[j++] = "relro";
            margs[j++] = "-o"; margs[j++] = (char *)output;
            margs[j++] = "-s";
            margs[j++] = scrt1; margs[j++] = crti;
            margs[j++] = crtbegin;
            margs[j++] = "--as-needed";
            margs[j++] = (char *)object;
            margs[j++] = "--gc-sections";
            margs[j++] = "--build-id=none";
            margs[j++] = "-z";
            margs[j++] = "noseparate-code";
            if (pack_relative) {
                margs[j++] = "-z"; margs[j++] = "pack-relative-relocs";
            }
            if (need_math) margs[j++] = libm6;
            margs[j++] = libc6;
            margs[j++] = crtend; margs[j++] = crtn;
            margs[j] = NULL;
            if (!run_linker_quiet("ld.bfd", margs))
                return 0;
        }
    }
    /* The exact ld line the cc driver produced (see the
       size-trim comment in bridge_finish for -s,
       --build-id=none and -z noseparate-code). */
    char *args[44] = {(char *)"ld.bfd"};
    int i = 1;
    args[i++] = "--eh-frame-hdr";
    args[i++] = "-m"; args[i++] = "elf_x86_64";
    args[i++] = "--hash-style=gnu";
    args[i++] = "--as-needed";
    args[i++] = "--dynamic-linker";
    args[i++] = "/lib64/ld-linux-x86-64.so.2";
    args[i++] = "-pie";
    args[i++] = "-z"; args[i++] = "now";
    args[i++] = "-z"; args[i++] = "relro";
    args[i++] = "-o"; args[i++] = (char *)output;
    args[i++] = "-s";
    args[i++] = scrt1; args[i++] = crti; args[i++] = crtbegin;
    args[i++] = "--as-needed";
    args[i++] = (char *)object;
    args[i++] = "--gc-sections";
    args[i++] = "--build-id=none";
    args[i++] = "-z"; args[i++] = "noseparate-code";
    if (pack_relative) {
        args[i++] = "-z"; args[i++] = "pack-relative-relocs";
    }
    if (need_math) args[i++] = libm;
    args[i++] = libgcc;
    args[i++] = "--push-state"; args[i++] = "--as-needed";
    args[i++] = gcc_s; args[i++] = "--pop-state";
    args[i++] = libc;
    args[i++] = libgcc;
    args[i++] = "--push-state"; args[i++] = "--as-needed";
    args[i++] = gcc_s; args[i++] = "--pop-state";
    args[i++] = crtend; args[i++] = crtn;
    args[i] = NULL;
    return run_linker_quiet("ld.bfd", args);
}
#endif
