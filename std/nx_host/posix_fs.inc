/* SPDX-License-Identifier: MIT */
/* nx_host.c fragment: posix_fs (filesystem helpers, split
   from posix_fs_async.inc at 0.110 for the 1200-line rule).
   Included by std/nx_host.c inside the POSIX branch,
   original order. */
/* ---- filesystem helpers ---- */
long long nx2_fs_copy(const char *src, const char *dst) {
    int in = open(src, O_RDONLY);
    if (in < 0) return nx2_neg_errno();
    struct stat st;
    if (fstat(in, &st)) { int saved = errno; close(in); return -saved; }
    int out = open(dst, O_WRONLY | O_CREAT, st.st_mode & 0777);
    if (out < 0) { int saved = errno; close(in); return -saved; }
    // Compare open files, including hard links, before touching data.
    struct stat target;
    int error = 0;
    if (fstat(out, &target)) error = errno;
    else if (st.st_dev == target.st_dev && st.st_ino == target.st_ino)
        error = EINVAL;
    else if (S_ISREG(target.st_mode) && ftruncate(out, 0)) error = errno;
    if (error) { close(in); close(out); return -error; }
    char chunk[65536];
    long long total = 0;
    for (;;) {
        ssize_t n = read(in, chunk, sizeof(chunk));
        if (n < 0 && errno == EINTR) continue;
        if (n < 0) { int saved = errno; close(in); close(out); return -saved; }
        if (!n) break;
        ssize_t done = 0;
        while (done < n) {
            ssize_t wrote = write(out, chunk + done, (size_t)(n - done));
            if (wrote < 0 && errno == EINTR) continue;
            if (wrote <= 0) {
                int saved = errno;
                close(in); close(out);
                return -saved;
            }
            done += wrote;
        }
        total += n;
    }
    if (close(in)) error = errno;
    if (close(out) && !error) error = errno;
    if (error) return -error;
    return total;
}
static int temp_path(char *buf, size_t size, const char *dir,
                     const char *prefix, const char *suffix) {
    int n = snprintf(buf, size, "%s/%sXXXXXX%s", dir, prefix, suffix);
    return n < 0 || (size_t)n >= size ? -ENAMETOOLONG : 0;
}
int nx2_fs_mkstemp(const char *dir, const char *prefix, const char *suffix) {
    char path[PATH_MAX];
    int rc = temp_path(path, sizeof(path), dir, prefix, "");
    if (rc) return rc;
    int fd = mkstemp(path);
    if (fd < 0) return nx2_neg_errno();
    close(fd);
    if (suffix && *suffix) {
        char renamed[PATH_MAX];
        int n = snprintf(renamed, sizeof(renamed), "%s%s", path, suffix);
        if (n < 0 || (size_t)n >= sizeof(renamed) || rename(path, renamed)) {
            int saved = errno;
            unlink(path);
            return saved ? -saved : -ENAMETOOLONG;
        }
        strcpy(path, renamed);
    }
    return set_out_text(path);
}

/* Item 26 unsafe-audit fixes: fd-based temp creation so
   atomic_write never reopens/chmods by path (the reopen
   was a symlink-swap TOCTOU), plus fixed-arity shims for
   the variadic libc calls (open/fcntl/ioctl) the .nx
   layer previously declared in fixed form, an _exit
   seam replacing the hardcoded x86-64 exit_group
   syscall number, and a weak XCreateIC shim so the
   variadic Xlib call is made from C with a correct
   prototype (weak: programs that do not link -lX11
   still link, the shim returns 0 = no input context). */
int nx2_fs_mkstemp_fd(const char *dir, const char *prefix) {
    char path[PATH_MAX];
    int rc = temp_path(path, sizeof(path), dir, prefix, "");
    if (rc) return rc;
    int fd = mkstemp(path);
    if (fd < 0) return nx2_neg_errno();
#ifdef FD_CLOEXEC
    int flags = fcntl(fd, F_GETFD);
    if (flags >= 0) fcntl(fd, F_SETFD, flags | FD_CLOEXEC);
#endif
    rc = set_out_text(path); /* returns length, <0 error */
    if (rc < 0) { close(fd); unlink(path); return rc; }
    return fd;
}
int nx2_fd_chmod(int fd, int mode) {
    return fchmod(fd, (mode_t)mode) ? nx2_neg_errno() : 0;
}
int nx2_open_flags(const char *path, int flags) {
    if (!path) return -EINVAL;
    /* No O_CREAT/O_TMPFILE: those need the mode argument
       this fixed-arity seam deliberately does not take. */
    if (flags & O_CREAT) return -EINVAL;
#ifdef O_TMPFILE
    if ((flags & O_TMPFILE) == O_TMPFILE) return -EINVAL;
#endif
    int fd = open(path, flags);
    return fd < 0 ? nx2_neg_errno() : fd;
}
int nx2_fcntl_int(int fd, int cmd, int arg) {
    int rc = fcntl(fd, cmd, arg);
    return rc < 0 ? nx2_neg_errno() : rc;
}
#include <sys/ioctl.h>
int nx2_ioctl_ptr(int fd, long long request, long long addr) {
    int rc = ioctl(fd, (unsigned long)request,
                   (void *)(uintptr_t)addr);
    return rc < 0 ? nx2_neg_errno() : rc;
}
int nx2_exit_group(int code) {
    _exit(code);
    return 0; /* unreachable */
}
#if defined(__ELF__)
__attribute__((weak)) extern void *XCreateIC(void *im, ...);
long long nx2_xcreate_ic(long long im, const char *name1,
                         long long value1, const char *name2,
                         long long value2) {
    if (!XCreateIC) return 0;
    return (long long)(uintptr_t)XCreateIC(
        (void *)(uintptr_t)im, name1, (void *)(uintptr_t)value1,
        name2, (void *)(uintptr_t)value2, (void *)NULL);
}
#else
long long nx2_xcreate_ic(long long im, const char *name1,
                         long long value1, const char *name2,
                         long long value2) {
    (void)im; (void)name1; (void)value1;
    (void)name2; (void)value2;
    return 0; /* XIM input context unavailable off ELF */
}
#endif

/* Pty exec preparation (item 26): everything the forked
   child needs is built BEFORE fork -- the merged
   environment array (inherited environ with overrides
   applied, pointers borrowed from environ and from the
   caller's override strings), the PATH candidate list
   (effective PATH = override PATH if given, else the
   inherited PATH, else /bin:/usr/bin, the execvp
   rules), and per-candidate /bin/sh argv for the
   ENOEXEC script fallback execvp performs. The child
   then only calls execve (async-signal-safe): no
   setenv, no execvp PATH search, no getenv, no
   allocation after fork. Handles are small ints into a
   fixed table; the parent releases after fork (the
   child's copy is unaffected), a failed exec returns
   the errno execvp would have reported (EACCES wins
   over ENOENT when any candidate was not executable). */
enum { PTY_EXEC_MAX = 64 };
typedef struct {
    int used;
    char **argv;
    char **envp;
    char **candidates;
    char ***sh_argvs;
    int candidate_count;
} PtyExec;
static PtyExec pty_exec_table[PTY_EXEC_MAX];
static pthread_mutex_t pty_exec_lock = PTHREAD_MUTEX_INITIALIZER;
static void pty_exec_clear(PtyExec *slot) {
    if (slot->candidates) {
        for (int i = 0; i < slot->candidate_count; i++) {
            free(slot->candidates[i]);
            if (slot->sh_argvs) free(slot->sh_argvs[i]);
        }
    }
    free(slot->candidates);
    free(slot->sh_argvs);
    free(slot->envp);
    memset(slot, 0, sizeof(*slot));
}
int nx2_pty_exec_prepare(const char *file, long long argv_addr,
                         long long env_addr, int env_count) {
    char **argv = (char **)(uintptr_t)argv_addr;
    char **overrides = (char **)(uintptr_t)env_addr;
    if (!file || !*file || !argv || !argv[0] ||
        env_count < 0 || env_count > 256 ||
        (env_count > 0 && !overrides))
        return -EINVAL;
    int argc = 0;
    while (argv[argc]) argc++;
    const char *path_value = NULL;
    for (int j = 0; j < env_count; j++) {
        if (!overrides[j] || !strchr(overrides[j], '=') ||
            overrides[j][0] == '=')
            return -EINVAL;
        if (!strncmp(overrides[j], "PATH=", 5))
            path_value = overrides[j] + 5;
    }
    if (!path_value) path_value = getenv("PATH");
    if (!path_value) path_value = "/bin:/usr/bin";
    PtyExec built;
    memset(&built, 0, sizeof(built));
    built.argv = argv;
    int env_total = 0;
    while (environ && environ[env_total]) env_total++;
    built.envp = calloc((size_t)env_total + (size_t)env_count + 1,
                        sizeof(char *));
    if (!built.envp) return -ENOMEM;
    int env_used = 0;
    for (int i = 0; i < env_total; i++) {
        int overridden = 0;
        for (int j = 0; j < env_count; j++) {
            size_t name_len = strcspn(overrides[j], "=");
            if (!strncmp(environ[i], overrides[j], name_len) &&
                environ[i][name_len] == '=')
                overridden = 1;
        }
        if (!overridden) built.envp[env_used++] = environ[i];
    }
    for (int j = 0; j < env_count; j++)
        built.envp[env_used++] = overrides[j];
    built.envp[env_used] = NULL;
    /* Candidate list. */
    int cap = 0;
    const char *cursor = path_value;
    for (;;) {
        char candidate[PATH_MAX];
        if (strchr(file, '/')) {
            if (strlen(file) >= sizeof(candidate)) {
                pty_exec_clear(&built);
                return -ENAMETOOLONG;
            }
            strcpy(candidate, file);
        } else {
            const char *colon = strchr(cursor, ':');
            size_t dir_len = colon ? (size_t)(colon - cursor)
                                   : strlen(cursor);
            const char *dir = dir_len ? cursor : ".";
            size_t use_len = dir_len ? dir_len : 1;
            if (use_len + strlen(file) + 2 > sizeof(candidate)) {
                pty_exec_clear(&built);
                return -ENAMETOOLONG;
            }
            memcpy(candidate, dir, use_len);
            candidate[use_len] = '/';
            strcpy(candidate + use_len + 1, file);
        }
        if (built.candidate_count == cap) {
            cap = cap ? cap * 2 : 8;
            char **grown = realloc(built.candidates,
                                   (size_t)cap * sizeof(char *));
            char ***grown_sh = realloc(built.sh_argvs,
                                       (size_t)cap * sizeof(char **));
            if (!grown || !grown_sh) {
                if (grown) built.candidates = grown;
                if (grown_sh) built.sh_argvs = grown_sh;
                pty_exec_clear(&built);
                return -ENOMEM;
            }
            built.candidates = grown;
            built.sh_argvs = grown_sh;
        }
        int at = built.candidate_count;
        built.candidates[at] = strdup(candidate);
        built.sh_argvs[at] = calloc((size_t)argc + 2,
                                    sizeof(char *));
        if (!built.candidates[at] || !built.sh_argvs[at]) {
            built.candidate_count = at + 1;
            pty_exec_clear(&built);
            return -ENOMEM;
        }
        built.sh_argvs[at][0] = built.candidates[at];
        built.sh_argvs[at][1] = built.candidates[at];
        for (int i = 1; i < argc; i++)
            built.sh_argvs[at][i + 1] = argv[i];
        built.sh_argvs[at][argc + 1] = NULL;
        built.candidate_count = at + 1;
        if (strchr(file, '/')) break;
        if (!strchr(cursor, ':')) break;
        cursor = strchr(cursor, ':') + 1;
        if (built.candidate_count > 1024) {
            pty_exec_clear(&built);
            return -E2BIG;
        }
    }
    pthread_mutex_lock(&pty_exec_lock);
    int id = -1;
    for (int i = 0; i < PTY_EXEC_MAX; i++) {
        if (!pty_exec_table[i].used) { id = i; break; }
    }
    if (id >= 0) {
        built.used = 1;
        pty_exec_table[id] = built;
    }
    pthread_mutex_unlock(&pty_exec_lock);
    if (id < 0) {
        pty_exec_clear(&built);
        return -ENOSPC;
    }
    return id;
}
int nx2_pty_exec_run(int handle) {
    if (handle < 0 || handle >= PTY_EXEC_MAX) return EINVAL;
    PtyExec *slot = &pty_exec_table[handle];
    if (!slot->used) return EINVAL;
    int last = ENOENT;
    int saw_eacces = 0;
    for (int i = 0; i < slot->candidate_count; i++) {
        execve(slot->candidates[i], slot->argv, slot->envp);
        int err = errno;
        if (err == ENOEXEC) {
            execve("/bin/sh", slot->sh_argvs[i], slot->envp);
            err = errno;
        }
        if (err == EACCES) saw_eacces = 1;
        last = err;
        if (slot->candidate_count == 1) break;
        if (err != ENOENT && err != ENOTDIR && err != EACCES &&
            err != ELOOP && err != ENAMETOOLONG &&
            err != ENOEXEC)
            break;
    }
    return saw_eacces ? EACCES : last;
}
int nx2_pty_exec_release(int handle) {
    if (handle < 0 || handle >= PTY_EXEC_MAX) return -EINVAL;
    pthread_mutex_lock(&pty_exec_lock);
    if (!pty_exec_table[handle].used) {
        pthread_mutex_unlock(&pty_exec_lock);
        return -EINVAL;
    }
    pty_exec_clear(&pty_exec_table[handle]);
    pthread_mutex_unlock(&pty_exec_lock);
    return 0;
}

int nx2_fs_mkdtemp(const char *dir, const char *prefix) {
    char path[PATH_MAX];
    int rc = temp_path(path, sizeof(path), dir, prefix, "");
    if (rc) return rc;
    if (!mkdtemp(path)) return nx2_neg_errno();
    return set_out_text(path);
}
int nx2_fs_symlink(const char *src, const char *dst) {
    return symlink(src, dst) ? nx2_neg_errno() : 0;
}
int nx2_fs_readlink(const char *path) {
    char buf[PATH_MAX];
    ssize_t n = readlink(path, buf, sizeof(buf) - 1);
    if (n < 0) return nx2_neg_errno();
    buf[n] = 0;
    return set_out_text(buf);
}
int nx2_fs_chmod(const char *path, int mode) {
    return chmod(path, (mode_t)mode) ? nx2_neg_errno() : 0;
}
int nx2_fs_utime(const char *path, long long atime, long long mtime) {
    struct timespec times[2];
    times[0].tv_sec = (time_t)atime; times[0].tv_nsec = 0;
    times[1].tv_sec = (time_t)mtime; times[1].tv_nsec = 0;
    return utimensat(AT_FDCWD, path, times, 0) ? nx2_neg_errno() : 0;
}
long long nx2_fs_disk_usage(const char *path, int field) {
    struct statvfs vfs;
    if (statvfs(path, &vfs)) return nx2_neg_errno();
    unsigned long long block = vfs.f_frsize;
    if (field == 0) return (long long)(vfs.f_blocks * block);
    if (field == 1) return (long long)((vfs.f_blocks - vfs.f_bfree) * block);
    return (long long)(vfs.f_bavail * block);
}
int nx2_fs_which(const char *name) {
    if (strchr(name, '/'))
        return access(name, X_OK) ? -ENOENT : set_out_text(name);
    const char *path = getenv("PATH");
    if (!path) path = "/usr/bin:/bin";
    char candidate[PATH_MAX];
    const char *cursor = path;
    while (*cursor) {
        const char *colon = strchr(cursor, ':');
        size_t dir_len = colon ? (size_t)(colon - cursor) : strlen(cursor);
        if (dir_len + strlen(name) + 2 < sizeof(candidate)) {
            memcpy(candidate, cursor, dir_len);
            candidate[dir_len] = '/';
            strcpy(candidate + dir_len + 1, name);
            if (!access(candidate, X_OK)) return set_out_text(candidate);
        }
        if (!colon) break;
        cursor = colon + 1;
    }
    return -ENOENT;
}
static int write_staged_to(const char *path, int append) {
    int flags = O_WRONLY | O_CREAT | (append ? O_APPEND : O_TRUNC);
    int fd = open(path, flags, 0666);
    if (fd < 0) return nx2_neg_errno();
    size_t done = 0;
    while (done < stage_len) {
        ssize_t n = write(fd, stage_buf + done, stage_len - done);
        if (n < 0 && errno == EINTR) continue;
        if (n <= 0) { int saved = errno; close(fd); return -saved; }
        done += (size_t)n;
    }
    if (close(fd)) return nx2_neg_errno();
    return (int)stage_len;
}
int nx2_fs_append_staged(const char *path) { return write_staged_to(path, 1); }
int nx2_fs_write_staged(const char *path) { return write_staged_to(path, 0); }

/* Bulk whole-file IO directly on a String descriptor
   (Phase 8): io_open_read_bytes/write_bytes previously copied
   byte-by-byte through an alloc slice (seq_read 562ms vs Go
   42ms at 4x64MiB, RSS holding both copies). The descriptor
   layout contract matches nx2_stage_from_addr /
   nx2_out_copy_to_addr. Read: caller reserved limit+1 bytes;
   returns count, -errno, or -EFBIG past limit. Write: bytes
   are written straight from the String, no staged copy. */
static int string_desc(long long addr, unsigned char **bytes,
                       long long *len, long long *cap) {
    if (!addr) return -EINVAL;
    memcpy(bytes, (const void *)(uintptr_t)addr, sizeof(*bytes));
    memcpy(len, (const char *)(uintptr_t)addr + sizeof(*bytes),
           sizeof(*len));
    memcpy(cap, (const char *)(uintptr_t)addr + 2 * sizeof(*bytes),
           sizeof(*cap));
    return 0;
}
long long nx2_fs_read(const char *path, long long limit, long long addr) {
    unsigned char *bytes; long long len, cap;
    if (limit < 0 || string_desc(addr, &bytes, &len, &cap) ||
        cap < limit + 1 || (limit >= 0 && !bytes))
        return -EINVAL;
    int fd = open(path, O_RDONLY);
    if (fd < 0) return nx2_neg_errno();
    long long done = 0;
    for (;;) {
        ssize_t n = read(fd, bytes + done,
                         (size_t)(limit + 1 - done));
        if (n < 0 && errno == EINTR) continue;
        if (n < 0) { int saved = errno; close(fd); return -saved; }
        if (!n) break;
        done += n;
        if (done > limit) { close(fd); return -EFBIG; }
    }
    if (close(fd)) return nx2_neg_errno();
    memcpy((char *)(uintptr_t)addr + sizeof(bytes), &done,
           sizeof(done));
    return done;
}
long long nx2_fs_write_from_addr(const char *path, long long addr) {
    unsigned char *bytes; long long len, cap;
    if (string_desc(addr, &bytes, &len, &cap) || len < 0 ||
        (len > 0 && !bytes))
        return -EINVAL;
    int fd = open(path, O_WRONLY | O_CREAT | O_TRUNC, 0666);
    if (fd < 0) return nx2_neg_errno();
    long long done = 0;
    while (done < len) {
        ssize_t n = write(fd, bytes + done, (size_t)(len - done));
        if (n < 0 && errno == EINTR) continue;
        if (n <= 0) { int saved = errno; close(fd); return -saved; }
        done += n;
    }
    if (close(fd)) return nx2_neg_errno();
    return done;
}

/* Streaming fd IO (0.122 tranche C, std/stream.nx): the seam
   previously had only whole-file read/write, so no caller
   could stream, seek or fsync. These are one syscall each
   (EINTR retried internally); buffering, short-count loops
   and policy live in std/stream.nx. Errors are -errno.
   Modes: 0 read, 1 write/truncate, 2 append,
   3 read-write (must exist), 4 read-write/truncate. */
int nx2_fd_open(const char *path, int mode) {
    int flags;
    switch (mode) {
    case 0: flags = O_RDONLY; break;
    case 1: flags = O_WRONLY | O_CREAT | O_TRUNC; break;
    case 2: flags = O_WRONLY | O_CREAT | O_APPEND; break;
    case 3: flags = O_RDWR; break;
    case 4: flags = O_RDWR | O_CREAT | O_TRUNC; break;
    default: return -EINVAL;
    }
#ifdef O_CLOEXEC
    flags |= O_CLOEXEC;
#endif
    int fd = open(path, flags, 0666);
    return fd < 0 ? nx2_neg_errno() : fd;
}
/* One read into a String descriptor buffer (caller reserved
   at least max bytes); sets the String length, returns the
   count (0 = EOF) or -errno. Same descriptor contract as
   nx2_fs_read. */
long long nx2_fd_read(int fd, long long addr, long long max) {
    unsigned char *bytes; long long len, cap;
    if (max < 0 || string_desc(addr, &bytes, &len, &cap) ||
        cap < max || (max > 0 && !bytes))
        return -EINVAL;
    ssize_t n;
    do { n = read(fd, bytes, (size_t)max); }
    while (n < 0 && errno == EINTR);
    if (n < 0) return nx2_neg_errno();
    long long done = (long long)n;
    memcpy((char *)(uintptr_t)addr + sizeof(bytes), &done,
           sizeof(done));
    return done;
}
/* One write of count bytes from a String descriptor at
   offset; returns bytes written (may be short) or -errno. */
long long nx2_fd_write(int fd, long long addr,
                       long long offset, long long count) {
    unsigned char *bytes; long long len, cap;
    if (string_desc(addr, &bytes, &len, &cap) || offset < 0 ||
        count < 0 || offset > len || count > len - offset ||
        (count > 0 && !bytes))
        return -EINVAL;
    ssize_t n;
    do { n = write(fd, bytes + offset, (size_t)count); }
    while (n < 0 && errno == EINTR);
    return n < 0 ? nx2_neg_errno() : (long long)n;
}
long long nx2_fd_seek(int fd, long long offset, int whence) {
    int how;
    switch (whence) {
    case 0: how = SEEK_SET; break;
    case 1: how = SEEK_CUR; break;
    case 2: how = SEEK_END; break;
    default: return -EINVAL;
    }
    off_t pos = lseek(fd, (off_t)offset, how);
    return pos < 0 ? nx2_neg_errno() : (long long)pos;
}
int nx2_fd_sync(int fd) {
    int rc;
    do { rc = fsync(fd); } while (rc && errno == EINTR);
    return rc ? nx2_neg_errno() : 0;
}
int nx2_fd_close(int fd) {
    return close(fd) ? nx2_neg_errno() : 0;
}
long long nx2_fd_size(int fd) {
    struct stat st;
    if (fstat(fd, &st)) return nx2_neg_errno();
    if (!S_ISREG(st.st_mode)) return -ESPIPE;
    return (long long)st.st_size;
}
int nx2_fd_truncate(int fd, long long size) {
    if (size < 0) return -EINVAL;
    int rc;
    do { rc = ftruncate(fd, (off_t)size); }
    while (rc && errno == EINTR);
    return rc ? nx2_neg_errno() : 0;
}

/* Memory-mapped files (0.122 read-only, write support
   added tranche D; std/mmap.nx). Handles are
   generation*64+slot into a fixed table (64 concurrent
   mappings); a stale handle after close/reopen fails the
   generation check with -EBADF instead of aliasing the
   new mapping. The .nx MappedFile class owns the handle
   (RAII unmap, bounds checks before every access); this
   seam re-checks bounds and writability so a forged
   handle/offset still cannot read or write outside the
   mapping, and a read-only mapping cannot be written
   through it (-EROFS). Concurrent close racing an access
   on the same handle is outside the safe API (move-only
   owner, mut close vs borrowed reads) and is not defended
   here, matching the other handle tables. Regular files
   only; an empty file is a valid zero-length mapping with
   no pages. Read-only mappings are MAP_PRIVATE; writable
   mappings are MAP_SHARED and keep the fd open for
   ftruncate/msync, so writes are visible through the
   file (after msync/close, and in practice through the
   page cache immediately). If the file is truncated
   externally after mapping, touching a page past the new
   EOF raises SIGBUS: inherent to mmap, documented in
   std/mmap.nx. */
#include <sys/mman.h>
enum { MMAP_MAX = 64 };
typedef struct {
    unsigned char *ptr;
    long long len;
    int fd;       /* kept open when writable, else -1 */
    int writable;
    int used;
    int generation;
} MmapSlot;
static MmapSlot mmap_slots[MMAP_MAX];
static MmapSlot *mmap_at(int handle) {
    if (handle < 0) return NULL;
    int slot = handle % MMAP_MAX;
    int generation = handle / MMAP_MAX;
    MmapSlot *entry = &mmap_slots[slot];
    if (!__atomic_load_n(&entry->used, __ATOMIC_SEQ_CST))
        return NULL;
    return entry->generation == generation ? entry : NULL;
}
/* mode: 0 = read-only existing, 1 = read/write existing,
   2 = create-or-truncate to `size` bytes, read/write.
   A size-0 create truncates the file to empty. */
int nx2_mmap_open_mode(const char *path, int mode,
                       long long size) {
    if (!path || mode < 0 || mode > 2 || size < 0)
        return -EINVAL;
    int writable = mode != 0;
    int flags = writable ? O_RDWR : O_RDONLY;
    if (mode == 2) flags |= O_CREAT;
#ifdef O_CLOEXEC
    flags |= O_CLOEXEC;
#endif
    int fd = open(path, flags, 0644);
    if (fd < 0) return nx2_neg_errno();
    struct stat st;
    if (fstat(fd, &st)) {
        int saved = errno; close(fd); return -saved;
    }
    if (S_ISDIR(st.st_mode)) { close(fd); return -EISDIR; }
    if (!S_ISREG(st.st_mode)) { close(fd); return -EINVAL; }
    long long len = (long long)st.st_size;
    if (mode == 2) {
        int rc;
        do { rc = ftruncate(fd, (off_t)size); }
        while (rc && errno == EINTR);
        if (rc) {
            int saved = errno; close(fd); return -saved;
        }
        len = size;
    }
    unsigned char *ptr = NULL;
    if (len > 0) {
        if ((unsigned long long)len >
                (unsigned long long)SIZE_MAX) {
            close(fd); return -EFBIG;
        }
        void *mapped = mmap(NULL, (size_t)len,
            writable ? PROT_READ | PROT_WRITE : PROT_READ,
            writable ? MAP_SHARED : MAP_PRIVATE, fd, 0);
        if (mapped == MAP_FAILED) {
            int saved = errno; close(fd); return -saved;
        }
        ptr = (unsigned char *)mapped;
    }
    if (!writable) close(fd); /* mapping keeps file alive */
    for (int i = 0; i < MMAP_MAX; i++) {
        int expected = 0;
        if (__atomic_compare_exchange_n(&mmap_slots[i].used,
                &expected, 1, 0, __ATOMIC_SEQ_CST,
                __ATOMIC_SEQ_CST)) {
            if (mmap_slots[i].generation <= 0)
                mmap_slots[i].generation = 1;
            mmap_slots[i].ptr = ptr;
            mmap_slots[i].len = len;
            mmap_slots[i].fd = writable ? fd : -1;
            mmap_slots[i].writable = writable;
            return mmap_slots[i].generation * MMAP_MAX + i;
        }
    }
    if (ptr) munmap(ptr, (size_t)len);
    if (writable) close(fd);
    return -EMFILE;
}
int nx2_mmap_open(const char *path) {
    return nx2_mmap_open_mode(path, 0, 0);
}
long long nx2_mmap_length(int handle) {
    MmapSlot *entry = mmap_at(handle);
    return entry ? entry->len : -EBADF;
}
int nx2_mmap_byte(int handle, long long offset) {
    MmapSlot *entry = mmap_at(handle);
    if (!entry) return -EBADF;
    if (offset < 0 || offset >= entry->len || !entry->ptr)
        return -EINVAL;
    return entry->ptr[offset];
}
/* Bulk copy into a String descriptor (caller reserved at
   least count bytes); sets the String length. Same layout
   contract as nx2_fd_read. Returns count or -errno. */
long long nx2_mmap_copy(int handle, long long offset,
                        long long count, long long addr) {
    MmapSlot *entry = mmap_at(handle);
    if (!entry) return -EBADF;
    unsigned char *bytes; long long len, cap;
    if (offset < 0 || count < 0 || offset > entry->len ||
        count > entry->len - offset ||
        string_desc(addr, &bytes, &len, &cap) ||
        cap < count || (count > 0 && !bytes) ||
        (count > 0 && !entry->ptr))
        return -EINVAL;
    if (count > 0) memcpy(bytes, entry->ptr + offset,
                          (size_t)count);
    memcpy((char *)(uintptr_t)addr + sizeof(bytes), &count,
           sizeof(count));
    return count;
}
/* memchr over the mapping: offset of needle at/after start,
   -1 if absent, -(errno+1) on error (so -1 stays absent). */
long long nx2_mmap_find_byte(int handle, int needle,
                             long long start) {
    MmapSlot *entry = mmap_at(handle);
    if (!entry) return -(EBADF + 1);
    if (start < 0 || start > entry->len)
        return -(EINVAL + 1);
    if (start == entry->len) return -1;
    if (!entry->ptr) return -(EIO + 1);
    const unsigned char *hit = memchr(
        entry->ptr + start, needle,
        (size_t)(entry->len - start));
    return hit ? (long long)(hit - entry->ptr) : -1;
}
static MmapSlot *mmap_writable_at(int handle, int *neg) {
    MmapSlot *entry = mmap_at(handle);
    if (!entry) { *neg = -EBADF; return NULL; }
    if (!entry->writable) { *neg = -EROFS; return NULL; }
    *neg = 0;
    return entry;
}
int nx2_mmap_write_byte(int handle, long long offset,
                        int byte) {
    int neg;
    MmapSlot *entry = mmap_writable_at(handle, &neg);
    if (!entry) return neg;
    if (offset < 0 || offset >= entry->len || !entry->ptr)
        return -EINVAL;
    entry->ptr[offset] = (unsigned char)byte;
    return 0;
}
/* Copy count bytes from a String descriptor at src_lo into
   the mapping at offset. Returns count or -errno; the
   whole range is validated before any byte is written. */
long long nx2_mmap_write(int handle, long long offset,
                         long long addr, long long src_lo,
                         long long count) {
    int neg;
    MmapSlot *entry = mmap_writable_at(handle, &neg);
    if (!entry) return neg;
    unsigned char *bytes; long long len, cap;
    if (offset < 0 || count < 0 || offset > entry->len ||
        count > entry->len - offset ||
        string_desc(addr, &bytes, &len, &cap) ||
        src_lo < 0 || src_lo > len || count > len - src_lo ||
        (count > 0 && (!bytes || !entry->ptr)))
        return -EINVAL;
    if (count > 0) memcpy(entry->ptr + offset,
                          bytes + src_lo, (size_t)count);
    return count;
}
long long nx2_mmap_fill(int handle, long long offset,
                        long long count, int byte) {
    int neg;
    MmapSlot *entry = mmap_writable_at(handle, &neg);
    if (!entry) return neg;
    if (offset < 0 || count < 0 || offset > entry->len ||
        count > entry->len - offset ||
        (count > 0 && !entry->ptr))
        return -EINVAL;
    if (count > 0) memset(entry->ptr + offset, byte,
                          (size_t)count);
    return count;
}
/* Flush dirty pages to the file (msync MS_SYNC). A
   read-only mapping syncs as a no-op success. */
int nx2_mmap_sync(int handle) {
    MmapSlot *entry = mmap_at(handle);
    if (!entry) return -EBADF;
    if (!entry->writable || !entry->ptr || entry->len == 0)
        return 0;
    if (msync(entry->ptr, (size_t)entry->len, MS_SYNC))
        return nx2_neg_errno();
    return 0;
}
/* Resize a writable mapping: ftruncate + remap. Growing
   zero-fills the new region (file semantics); shrinking
   discards the tail. On failure the old size/mapping are
   restored where possible; if even that fails the slot is
   left as a valid empty mapping and the error is returned
   (the .nx layer re-reads the length after an error). */
int nx2_mmap_resize(int handle, long long new_len) {
    int neg;
    MmapSlot *entry = mmap_writable_at(handle, &neg);
    if (!entry) return neg;
    if (new_len < 0) return -EINVAL;
    if (new_len == entry->len) return 0;
    if ((unsigned long long)new_len >
            (unsigned long long)SIZE_MAX)
        return -EFBIG;
    unsigned char *old_ptr = entry->ptr;
    long long old_len = entry->len;
    if (new_len < old_len && old_ptr)
        munmap(old_ptr, (size_t)old_len);
    int rc;
    do { rc = ftruncate(entry->fd, (off_t)new_len); }
    while (rc && errno == EINTR);
    if (rc) {
        int saved = errno;
        if (new_len < old_len && old_len > 0) {
            void *back = mmap(NULL, (size_t)old_len,
                PROT_READ | PROT_WRITE, MAP_SHARED,
                entry->fd, 0);
            if (back == MAP_FAILED) {
                entry->ptr = NULL; entry->len = 0;
            } else entry->ptr = (unsigned char *)back;
        }
        return -saved;
    }
    if (new_len >= old_len && old_ptr)
        munmap(old_ptr, (size_t)old_len);
    entry->ptr = NULL;
    entry->len = new_len;
    if (new_len == 0) return 0;
    void *mapped = mmap(NULL, (size_t)new_len,
        PROT_READ | PROT_WRITE, MAP_SHARED, entry->fd, 0);
    if (mapped == MAP_FAILED) {
        int saved = errno;
        /* Roll the file back and remap the old length. */
        do { rc = ftruncate(entry->fd, (off_t)old_len); }
        while (rc && errno == EINTR);
        if (old_len > 0) {
            void *back = mmap(NULL, (size_t)old_len,
                PROT_READ | PROT_WRITE, MAP_SHARED,
                entry->fd, 0);
            if (back == MAP_FAILED) {
                entry->ptr = NULL; entry->len = 0;
            } else {
                entry->ptr = (unsigned char *)back;
                entry->len = old_len;
            }
        } else entry->len = 0;
        return -saved;
    }
    entry->ptr = (unsigned char *)mapped;
    return 0;
}
int nx2_mmap_close(int handle) {
    MmapSlot *entry = mmap_at(handle);
    if (!entry) return -EBADF;
    unsigned char *ptr = entry->ptr;
    long long len = entry->len;
    int fd = entry->fd;
    entry->ptr = NULL;
    entry->len = 0;
    entry->fd = -1;
    entry->writable = 0;
    entry->generation++;
    /* Retire the slot rather than wrap the handle space. */
    if (entry->generation < 16777216)
        __atomic_store_n(&entry->used, 0, __ATOMIC_SEQ_CST);
    int neg = 0;
    if (ptr && munmap(ptr, (size_t)len))
        neg = nx2_neg_errno();
    if (fd >= 0 && close(fd) && !neg)
        neg = nx2_neg_errno();
    return neg;
}
