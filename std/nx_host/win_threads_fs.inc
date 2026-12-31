/* SPDX-License-Identifier: MIT */
/* nx_host.c fragment (0.85 split): win_threads_fs. Included by
   std/nx_host.c inside the _WIN32 branch, original order. */
#include <io.h> /* _open_osfhandle (used below, item28-B) */
#include <fcntl.h> /* _O_BINARY/_O_NOINHERIT */
#include <sys/stat.h>
#include <stdlib.h> /* _exit */
/* ---- threading primitives ---- */
typedef void (*Nx2Target)(long long);
enum { W_THREAD_MAX = 256, W_SYNC_MAX = 256 };
typedef struct {
    HANDLE handle;
    Nx2Target target;
    long long index;
    volatile LONG done;
    int used;
    long long call, cleanup, env, result;
    int own, has_result;
} WThreadSlot;
static WThreadSlot w_threads[W_THREAD_MAX];
static SRWLOCK w_thread_lock = SRWLOCK_INIT;
static volatile LONG w_thread_active;
static DWORD WINAPI w_thread_main(LPVOID arg) {
    WThreadSlot *slot = arg;
    if (slot->target) {
        slot->target(slot->index);
    } else {
        typedef long long (*Nx2ClosureCall)(long long);
        typedef void (*Nx2ClosureCleanup)(long long);
        Nx2ClosureCall call =
            (Nx2ClosureCall)(uintptr_t)slot->call;
        if (slot->has_result) slot->result = call(slot->env);
        else (void)call(slot->env);
        if (slot->own && slot->cleanup)
            ((Nx2ClosureCleanup)(uintptr_t)slot->cleanup)(
                slot->env);
    }
    InterlockedExchange(&slot->done, 1);
    InterlockedDecrement(&w_thread_active);
    return 0;
}
int nx2_thread_start(Nx2Target target, long long index) {
    if (!target) return -W_EINVAL;
    AcquireSRWLockExclusive(&w_thread_lock);
    int id = -1;
    for (int i = 0; i < W_THREAD_MAX; i++)
        if (!w_threads[i].used) { id = i; break; }
    if (id >= 0) {
        w_threads[id].used = 1;
        w_threads[id].handle = NULL;
        w_threads[id].done = 0;
        w_threads[id].target = target;
        w_threads[id].index = index;
        w_threads[id].call = 0;
        w_threads[id].result = 0;
    }
    ReleaseSRWLockExclusive(&w_thread_lock);
    if (id < 0) return -W_ENOSPC;
    InterlockedIncrement(&w_thread_active);
    HANDLE handle = CreateThread(NULL, 0, w_thread_main,
                                 &w_threads[id], 0, NULL);
    if (!handle) {
        int rc = w_last_neg();
        InterlockedDecrement(&w_thread_active);
        AcquireSRWLockExclusive(&w_thread_lock);
        w_threads[id].used = 0;
        ReleaseSRWLockExclusive(&w_thread_lock);
        return rc;
    }
    AcquireSRWLockExclusive(&w_thread_lock);
    w_threads[id].handle = handle;
    ReleaseSRWLockExclusive(&w_thread_lock);
    return id;
}
int nx2_thread_start_closure(long long call, long long cleanup,
                             long long env, long long own,
                             long long has_result) {
    if (!call) return -W_EINVAL;
    AcquireSRWLockExclusive(&w_thread_lock);
    int id = -1;
    for (int i = 0; i < W_THREAD_MAX; i++)
        if (!w_threads[i].used) { id = i; break; }
    if (id >= 0) {
        w_threads[id].used = 1;
        w_threads[id].handle = NULL;
        w_threads[id].done = 0;
        w_threads[id].target = NULL;
        w_threads[id].index = 0;
        w_threads[id].call = call;
        w_threads[id].cleanup = cleanup;
        w_threads[id].env = env;
        w_threads[id].own = own != 0;
        w_threads[id].has_result = has_result != 0;
        w_threads[id].result = 0;
    }
    ReleaseSRWLockExclusive(&w_thread_lock);
    if (id < 0) {
        if (own && cleanup) {
            typedef void (*Nx2ClosureCleanup)(long long);
            ((Nx2ClosureCleanup)(uintptr_t)cleanup)(env);
        }
        return -W_ENOSPC;
    }
    InterlockedIncrement(&w_thread_active);
    HANDLE handle = CreateThread(NULL, 0, w_thread_main,
                                 &w_threads[id], 0, NULL);
    if (!handle) {
        int rc = w_last_neg();
        InterlockedDecrement(&w_thread_active);
        AcquireSRWLockExclusive(&w_thread_lock);
        w_threads[id].used = 0;
        ReleaseSRWLockExclusive(&w_thread_lock);
        if (own && cleanup) {
            typedef void (*Nx2ClosureCleanup)(long long);
            ((Nx2ClosureCleanup)(uintptr_t)cleanup)(env);
        }
        return rc;
    }
    AcquireSRWLockExclusive(&w_thread_lock);
    w_threads[id].handle = handle;
    ReleaseSRWLockExclusive(&w_thread_lock);
    return id;
}
long long nx2_thread_result(int id) {
    if (id < 0 || id >= W_THREAD_MAX || !w_threads[id].used)
        return 0;
    return w_threads[id].result;
}
/* Current-context registry (0.92): thread-local on Windows
   (fibers are -ENOSYS there, so no task dimension). */
static _Thread_local long long w_ctx_current;
long long nx2_ctx_current_get(void) { return w_ctx_current; }
int nx2_ctx_current_set(long long state) {
    w_ctx_current = state;
    return 0;
}
static HANDLE w_thread_handle(int id, int *done) {
    if (id < 0 || id >= W_THREAD_MAX) return NULL;
    AcquireSRWLockShared(&w_thread_lock);
    HANDLE handle = w_threads[id].used ? w_threads[id].handle : NULL;
    if (done) *done = w_threads[id].used &&
                      InterlockedCompareExchange(&w_threads[id].done,
                                                 0, 0) != 0;
    ReleaseSRWLockShared(&w_thread_lock);
    return handle;
}
int nx2_thread_alive(int id) {
    int done = 0;
    HANDLE handle = w_thread_handle(id, &done);
    if (!handle) return -W_EBADF;
    if (done) return 0;
    return WaitForSingleObject(handle, 0) == WAIT_OBJECT_0 ? 0 : 1;
}
int nx2_thread_join(int id, long long timeout_ms) {
    HANDLE handle = w_thread_handle(id, NULL);
    if (!handle) return -W_EBADF;
    DWORD wait = WaitForSingleObject(handle, w_timeout_dword(timeout_ms));
    if (wait == WAIT_TIMEOUT) return -W_ETIMEDOUT;
    if (wait != WAIT_OBJECT_0) return w_last_neg();
    AcquireSRWLockExclusive(&w_thread_lock);
    if (w_threads[id].used && w_threads[id].handle == handle)
        w_threads[id].used = 0;
    ReleaseSRWLockExclusive(&w_thread_lock);
    CloseHandle(handle);
    return 0;
}
long long nx2_thread_ident(void) {
    return (long long)GetCurrentThreadId();
}
int nx2_thread_active(void) {
    return (int)InterlockedCompareExchange(&w_thread_active, 0, 0);
}

/* CRITICAL_SECTION is always recursive; the owner/count pair
   restores the POSIX errorcheck contract for non-recursive
   locks (self re-acquire -> -EDEADLK, foreign release ->
   -EPERM). Owner is only written by the holder, so the
   self-check before entering is race-free. */
typedef struct {
    CRITICAL_SECTION cs;
    int used;
    int recursive;
    DWORD owner;
    int count;
} WLockSlot;
static WLockSlot w_locks[W_SYNC_MAX];
static SRWLOCK w_sync_lock = SRWLOCK_INIT;
int nx2_lock_new(int recursive) {
    AcquireSRWLockExclusive(&w_sync_lock);
    int id = -1;
    for (int i = 0; i < W_SYNC_MAX; i++)
        if (!w_locks[i].used) { id = i; break; }
    if (id >= 0) {
        InitializeCriticalSection(&w_locks[id].cs);
        w_locks[id].used = 1;
        w_locks[id].recursive = recursive ? 1 : 0;
        w_locks[id].owner = 0;
        w_locks[id].count = 0;
    }
    ReleaseSRWLockExclusive(&w_sync_lock);
    return id < 0 ? -W_ENOSPC : id;
}
static WLockSlot *w_lock_at(int id) {
    return id >= 0 && id < W_SYNC_MAX && w_locks[id].used
               ? &w_locks[id] : NULL;
}
static void w_lock_claim(WLockSlot *slot) {
    DWORD self = GetCurrentThreadId();
    if (slot->owner == self) slot->count++;
    else { slot->owner = self; slot->count = 1; }
}
int nx2_lock_acquire(int id, long long timeout_ms) {
    WLockSlot *slot = w_lock_at(id);
    if (!slot) return -W_EBADF;
    if (!slot->recursive && slot->owner == GetCurrentThreadId())
        return -W_EDEADLK;
    if (timeout_ms < 0) {
        EnterCriticalSection(&slot->cs);
        w_lock_claim(slot);
        return 0;
    }
    ULONGLONG deadline = GetTickCount64() + (ULONGLONG)timeout_ms;
    for (;;) {
        if (TryEnterCriticalSection(&slot->cs)) {
            w_lock_claim(slot);
            return 0;
        }
        ULONGLONG now = GetTickCount64();
        if (now >= deadline) return -W_ETIMEDOUT;
        Sleep(deadline - now > 1 ? 1 : 0);
    }
}
int nx2_lock_release(int id) {
    WLockSlot *slot = w_lock_at(id);
    if (!slot) return -W_EBADF;
    if (slot->owner != GetCurrentThreadId()) return -W_EPERM;
    if (--slot->count == 0) slot->owner = 0;
    LeaveCriticalSection(&slot->cs);
    return 0;
}
int nx2_lock_free(int id) {
    AcquireSRWLockExclusive(&w_sync_lock);
    WLockSlot *slot = w_lock_at(id);
    int result;
    if (!slot) result = -W_EBADF;
    else if (slot->owner != 0) result = -W_EBUSY;
    else {
        DeleteCriticalSection(&slot->cs);
        slot->used = 0;
        result = 0;
    }
    ReleaseSRWLockExclusive(&w_sync_lock);
    return result;
}

typedef struct { HANDLE handle; int used; } WHandleSlot;
static WHandleSlot w_events[W_SYNC_MAX];
static WHandleSlot w_sems[W_SYNC_MAX];
static int w_handle_new(WHandleSlot *slots, HANDLE handle) {
    if (!handle) return w_last_neg();
    AcquireSRWLockExclusive(&w_sync_lock);
    int id = -1;
    for (int i = 0; i < W_SYNC_MAX; i++)
        if (!slots[i].used) { id = i; break; }
    if (id >= 0) {
        slots[id].handle = handle;
        slots[id].used = 1;
    }
    ReleaseSRWLockExclusive(&w_sync_lock);
    if (id < 0) { CloseHandle(handle); return -W_ENOSPC; }
    return id;
}
static HANDLE w_handle_at(WHandleSlot *slots, int id) {
    return id >= 0 && id < W_SYNC_MAX && slots[id].used
               ? slots[id].handle : NULL;
}
static int w_handle_free(WHandleSlot *slots, int id) {
    AcquireSRWLockExclusive(&w_sync_lock);
    HANDLE handle = w_handle_at(slots, id);
    if (handle) slots[id].used = 0;
    ReleaseSRWLockExclusive(&w_sync_lock);
    if (!handle) return -W_EBADF;
    CloseHandle(handle);
    return 0;
}
static int w_handle_wait(HANDLE handle, long long timeout_ms) {
    DWORD wait = WaitForSingleObject(handle, w_timeout_dword(timeout_ms));
    if (wait == WAIT_OBJECT_0) return 0;
    if (wait == WAIT_TIMEOUT) return -W_ETIMEDOUT;
    return w_last_neg();
}
int nx2_event_new(void) {
    /* Manual-reset, initially clear: Python threading.Event. */
    return w_handle_new(w_events, CreateEventA(NULL, TRUE, FALSE, NULL));
}
int nx2_event_set(int id, int on) {
    HANDLE handle = w_handle_at(w_events, id);
    if (!handle) return -W_EBADF;
    return (on ? SetEvent(handle) : ResetEvent(handle))
               ? 0 : w_last_neg();
}
int nx2_event_is_set(int id) {
    HANDLE handle = w_handle_at(w_events, id);
    if (!handle) return -W_EBADF;
    return WaitForSingleObject(handle, 0) == WAIT_OBJECT_0 ? 1 : 0;
}
int nx2_event_wait(int id, long long timeout_ms) {
    HANDLE handle = w_handle_at(w_events, id);
    return handle ? w_handle_wait(handle, timeout_ms) : -W_EBADF;
}
int nx2_event_free(int id) { return w_handle_free(w_events, id); }
int nx2_sem_new(long long value) {
    if (value < 0) return -W_EINVAL;
    LONG initial = value > 0x7fffffffLL ? 0x7fffffffL : (LONG)value;
    return w_handle_new(w_sems,
                        CreateSemaphoreA(NULL, initial, 0x7fffffffL, NULL));
}
int nx2_sem_acquire(int id, long long timeout_ms) {
    HANDLE handle = w_handle_at(w_sems, id);
    return handle ? w_handle_wait(handle, timeout_ms) : -W_EBADF;
}
int nx2_sem_release(int id) {
    HANDLE handle = w_handle_at(w_sems, id);
    if (!handle) return -W_EBADF;
    if (ReleaseSemaphore(handle, 1, NULL)) return 0;
    return GetLastError() == ERROR_TOO_MANY_POSTS ? -W_EINVAL
                                                   : w_last_neg();
}
int nx2_sem_free(int id) { return w_handle_free(w_sems, id); }

typedef struct { CONDITION_VARIABLE cv; int used; } WCondSlot;
static WCondSlot w_conds[W_SYNC_MAX];
int nx2_cond_new(void) {
    AcquireSRWLockExclusive(&w_sync_lock);
    int id = -1;
    for (int i = 0; i < W_SYNC_MAX; i++)
        if (!w_conds[i].used) { id = i; break; }
    if (id >= 0) {
        InitializeConditionVariable(&w_conds[id].cv);
        w_conds[id].used = 1;
    }
    ReleaseSRWLockExclusive(&w_sync_lock);
    return id < 0 ? -W_ENOSPC : id;
}
int nx2_cond_wait(int id, int lock_id, long long timeout_ms) {
    if (id < 0 || id >= W_SYNC_MAX || !w_conds[id].used) return -W_EBADF;
    WLockSlot *lock = w_lock_at(lock_id);
    if (!lock || lock->recursive) return -W_EINVAL;
    if (lock->owner != GetCurrentThreadId()) return -W_EPERM;
    /* SleepConditionVariableCS releases the section atomically;
       mirror that in the owner bookkeeping, then re-claim. */
    lock->owner = 0;
    lock->count = 0;
    BOOL ok = SleepConditionVariableCS(&w_conds[id].cv, &lock->cs,
                                       w_timeout_dword(timeout_ms));
    int err = ok ? 0 : (int)GetLastError();
    lock->owner = GetCurrentThreadId();
    lock->count = 1;
    if (ok) return 0;
    return err == ERROR_TIMEOUT ? -W_ETIMEDOUT : -W_EIO;
}
int nx2_cond_notify(int id, int all) {
    if (id < 0 || id >= W_SYNC_MAX || !w_conds[id].used) return -W_EBADF;
    if (all) WakeAllConditionVariable(&w_conds[id].cv);
    else WakeConditionVariable(&w_conds[id].cv);
    return 0;
}
int nx2_cond_free(int id) {
    AcquireSRWLockExclusive(&w_sync_lock);
    int ok = id >= 0 && id < W_SYNC_MAX && w_conds[id].used;
    if (ok) w_conds[id].used = 0; /* no destroy API for CVs */
    ReleaseSRWLockExclusive(&w_sync_lock);
    return ok ? 0 : -W_EBADF;
}

/* ---- filesystem helpers ---- */
long long nx2_fs_copy(const char *src, const char *dst) {
    if (!src || !dst) return -W_EINVAL;
    DWORD attrs = GetFileAttributesA(src);
    if (attrs == INVALID_FILE_ATTRIBUTES) return w_last_neg();
    if (attrs & FILE_ATTRIBUTE_DIRECTORY) return -W_EISDIR;
    HANDLE in = CreateFileA(src, GENERIC_READ, FILE_SHARE_READ, NULL,
                            OPEN_EXISTING, FILE_ATTRIBUTE_NORMAL, NULL);
    if (in == INVALID_HANDLE_VALUE) return w_last_neg();
    HANDLE out = CreateFileA(dst, GENERIC_WRITE, 0, NULL, CREATE_ALWAYS,
                             FILE_ATTRIBUTE_NORMAL, NULL);
    if (out == INVALID_HANDLE_VALUE) {
        int rc = w_last_neg();
        CloseHandle(in);
        return rc;
    }
    char chunk[65536];
    long long total = 0;
    int result = 0;
    for (;;) {
        DWORD got = 0;
        if (!ReadFile(in, chunk, sizeof(chunk), &got, NULL)) {
            result = w_last_neg();
            break;
        }
        if (!got) break;
        DWORD done = 0;
        while (done < got) {
            DWORD wrote = 0;
            if (!WriteFile(out, chunk + done, got - done, &wrote, NULL) ||
                !wrote) {
                result = wrote ? -W_EIO : w_last_neg();
                break;
            }
            done += wrote;
        }
        if (result) break;
        total += got;
    }
    CloseHandle(in);
    if (!CloseHandle(out) && !result) result = w_last_neg();
    return result ? result : total;
}
static volatile LONG w_temp_counter;
static int w_temp_path(char *buf, size_t size, const char *dir,
                       const char *prefix, const char *suffix) {
    if (!dir || !*dir) dir = ".";
    if (!prefix) prefix = "";
    if (!suffix) suffix = "";
    size_t dir_len = strlen(dir);
    const char *sep = dir_len && (dir[dir_len - 1] == '/' ||
                                  dir[dir_len - 1] == '\\')
                          ? "" : "\\";
    LARGE_INTEGER counter;
    QueryPerformanceCounter(&counter);
    unsigned long long mix =
        (unsigned long long)counter.QuadPart ^
        ((unsigned long long)GetCurrentProcessId() << 32) ^
        (unsigned long long)(unsigned)InterlockedIncrement(
            &w_temp_counter) * 2654435761ULL;
    int n = snprintf(buf, size, "%s%s%s%016llx%s", dir, sep, prefix,
                     mix, suffix);
    return n < 0 || (size_t)n >= size ? -W_ENAMETOOLONG : 0;
}
int nx2_fs_mkstemp(const char *dir, const char *prefix,
                   const char *suffix) {
    char path[4096];
    for (int attempt = 0; attempt < 100; attempt++) {
        int rc = w_temp_path(path, sizeof(path), dir, prefix, suffix);
        if (rc) return rc;
        HANDLE handle = CreateFileA(path, GENERIC_WRITE, 0, NULL,
                                    CREATE_NEW, FILE_ATTRIBUTE_NORMAL,
                                    NULL);
        if (handle != INVALID_HANDLE_VALUE) {
            CloseHandle(handle);
            return set_out_text(path);
        }
        if (GetLastError() != ERROR_FILE_EXISTS &&
            GetLastError() != ERROR_ALREADY_EXISTS)
            return w_last_neg();
    }
    return -W_EEXIST;
}

/* Item 26: fd-based temp (atomic_write TOCTOU fix),
   Windows twin of posix_fs.inc. The CRT fd wraps the
   CREATE_NEW handle; closing the fd closes the file. */
int nx2_fs_mkstemp_fd(const char *dir, const char *prefix) {
    char path[4096];
    for (int attempt = 0; attempt < 100; attempt++) {
        int rc = w_temp_path(path, sizeof(path), dir, prefix, "");
        if (rc) return rc;
        HANDLE handle = CreateFileA(path, GENERIC_WRITE, 0, NULL,
                                    CREATE_NEW, FILE_ATTRIBUTE_NORMAL,
                                    NULL);
        if (handle != INVALID_HANDLE_VALUE) {
            int fd = _open_osfhandle((intptr_t)handle,
                                     _O_BINARY | _O_NOINHERIT);
            if (fd < 0) {
                CloseHandle(handle);
                DeleteFileA(path);
                return -W_EIO;
            }
            rc = set_out_text(path); /* length, <0 error */
            if (rc < 0) { _close(fd); DeleteFileA(path); return rc; }
            return fd;
        }
        if (GetLastError() != ERROR_FILE_EXISTS &&
            GetLastError() != ERROR_ALREADY_EXISTS)
            return w_last_neg();
    }
    return -W_EEXIST;
}
int nx2_fd_chmod(int fd, int mode) {
    /* Only the read-only attribute maps, as nx2_fs_chmod. */
    HANDLE handle = (HANDLE)_get_osfhandle(fd);
    if (handle == INVALID_HANDLE_VALUE) return -W_EBADF;
    FILE_BASIC_INFO info;
    if (!GetFileInformationByHandleEx(handle, FileBasicInfo,
                                      &info, sizeof(info)))
        return w_last_neg();
    if (mode & 0200)
        info.FileAttributes &= ~FILE_ATTRIBUTE_READONLY;
    else
        info.FileAttributes |= FILE_ATTRIBUTE_READONLY;
    if (!info.FileAttributes)
        info.FileAttributes = FILE_ATTRIBUTE_NORMAL;
    return SetFileInformationByHandle(handle, FileBasicInfo,
                                      &info, sizeof(info))
               ? 0 : w_last_neg();
}
int nx2_exit_group(int code) {
    _exit(code);
    return 0; /* unreachable */
}

int nx2_fs_mkdtemp(const char *dir, const char *prefix) {
    char path[4096];
    for (int attempt = 0; attempt < 100; attempt++) {
        int rc = w_temp_path(path, sizeof(path), dir, prefix, "");
        if (rc) return rc;
        if (CreateDirectoryA(path, NULL)) return set_out_text(path);
        if (GetLastError() != ERROR_ALREADY_EXISTS) return w_last_neg();
    }
    return -W_EEXIST;
}
#ifndef SYMBOLIC_LINK_FLAG_ALLOW_UNPRIVILEGED_CREATE
#define SYMBOLIC_LINK_FLAG_ALLOW_UNPRIVILEGED_CREATE 0x2
#endif
int nx2_fs_symlink(const char *src, const char *dst) {
    if (!src || !dst) return -W_EINVAL;
    DWORD attrs = GetFileAttributesA(src);
    DWORD flags = SYMBOLIC_LINK_FLAG_ALLOW_UNPRIVILEGED_CREATE;
    if (attrs != INVALID_FILE_ATTRIBUTES &&
        (attrs & FILE_ATTRIBUTE_DIRECTORY))
        flags |= SYMBOLIC_LINK_FLAG_DIRECTORY;
    /* Without Developer Mode / SeCreateSymbolicLinkPrivilege
       this fails with ERROR_PRIVILEGE_NOT_HELD -> -EPERM. */
    return CreateSymbolicLinkA(dst, src, flags) ? 0 : w_last_neg();
}
int nx2_fs_readlink(const char *path) {
    if (!path) return -W_EINVAL;
    HANDLE handle = CreateFileA(
        path, 0, FILE_SHARE_READ | FILE_SHARE_WRITE | FILE_SHARE_DELETE,
        NULL, OPEN_EXISTING,
        FILE_FLAG_OPEN_REPARSE_POINT | FILE_FLAG_BACKUP_SEMANTICS, NULL);
    if (handle == INVALID_HANDLE_VALUE) return w_last_neg();
    unsigned char buffer[16384];
    DWORD got = 0;
    BOOL ok = DeviceIoControl(handle, FSCTL_GET_REPARSE_POINT, NULL, 0,
                              buffer, sizeof(buffer), &got, NULL);
    if (!ok) {
        /* FSCTL_GET_REPARSE_POINT is unimplemented under Wine
           (which also exposes no reparse attribute); fall back
           to the resolved target path (absolute, unlike the
           literal target the IOCTL returns). A non-link
           resolves to its own full path -> -EINVAL. */
        char resolved[4096], full[4096];
        DWORD n = GetFinalPathNameByHandleA(
            handle, resolved, sizeof(resolved), FILE_NAME_NORMALIZED);
        CloseHandle(handle);
        if (!n || n >= sizeof(resolved)) return -W_EIO;
        const char *text = resolved;
        if (!strncmp(text, "\\\\?\\", 4)) text += 4;
        DWORD fn = GetFullPathNameA(path, sizeof(full), full, NULL);
        if (fn && fn < sizeof(full) && !_stricmp(full, text))
            return -W_EINVAL; /* not a link */
        return set_out_text(text);
    }
    CloseHandle(handle);
    /* REPARSE_DATA_BUFFER, SymbolicLinkReparseBuffer layout. */
    if (got < 20) return -W_EINVAL;
    DWORD tag;
    unsigned short sub_off, sub_len, print_off, print_len;
    memcpy(&tag, buffer, sizeof(tag));
    if (tag != IO_REPARSE_TAG_SYMLINK) return -W_EINVAL;
    memcpy(&sub_off, buffer + 8, 2);
    memcpy(&sub_len, buffer + 10, 2);
    memcpy(&print_off, buffer + 12, 2);
    memcpy(&print_len, buffer + 14, 2);
    const unsigned char *names = buffer + 20; /* after Flags */
    const WCHAR *wide;
    int wide_len;
    if (print_len) {
        wide = (const WCHAR *)(names + print_off);
        wide_len = print_len / 2;
    } else {
        wide = (const WCHAR *)(names + sub_off);
        wide_len = sub_len / 2;
        if (wide_len > 4 && wide[0] == L'\\' && wide[1] == L'?' &&
            wide[2] == L'?' && wide[3] == L'\\') {
            wide += 4;
            wide_len -= 4;
        }
    }
    if ((const unsigned char *)wide + (size_t)wide_len * 2 >
        buffer + got)
        return -W_EINVAL;
    char text[4096];
    int n = WideCharToMultiByte(CP_UTF8, 0, wide, wide_len, text,
                                (int)sizeof(text) - 1, NULL, NULL);
    if (n <= 0) return -W_ENAMETOOLONG;
    text[n] = 0;
    return set_out_text(text);
}
int nx2_fs_chmod(const char *path, int mode) {
    if (!path) return -W_EINVAL;
    DWORD attrs = GetFileAttributesA(path);
    if (attrs == INVALID_FILE_ATTRIBUTES) return w_last_neg();
    /* Windows has no POSIX mode bits; only the read-only
       attribute maps (owner write bit). */
    if (mode & 0200) attrs &= ~(DWORD)FILE_ATTRIBUTE_READONLY;
    else attrs |= FILE_ATTRIBUTE_READONLY;
    return SetFileAttributesA(path, attrs) ? 0 : w_last_neg();
}
static FILETIME w_unix_to_filetime(long long seconds) {
    unsigned long long ticks =
        (unsigned long long)(seconds + 11644473600LL) * 10000000ULL;
    FILETIME ft;
    ft.dwLowDateTime = (DWORD)ticks;
    ft.dwHighDateTime = (DWORD)(ticks >> 32);
    return ft;
}
int nx2_fs_utime(const char *path, long long atime, long long mtime) {
    if (!path) return -W_EINVAL;
    HANDLE handle = CreateFileA(
        path, FILE_WRITE_ATTRIBUTES,
        FILE_SHARE_READ | FILE_SHARE_WRITE | FILE_SHARE_DELETE, NULL,
        OPEN_EXISTING, FILE_FLAG_BACKUP_SEMANTICS, NULL);
    if (handle == INVALID_HANDLE_VALUE) return w_last_neg();
    FILETIME access = w_unix_to_filetime(atime);
    FILETIME write = w_unix_to_filetime(mtime);
    BOOL ok = SetFileTime(handle, NULL, &access, &write);
    int err = ok ? 0 : w_last_neg();
    CloseHandle(handle);
    return err;
}
long long nx2_fs_disk_usage(const char *path, int field) {
    if (!path) return -W_EINVAL;
    char dir[4096];
    DWORD attrs = GetFileAttributesA(path);
    if (attrs == INVALID_FILE_ATTRIBUTES) return w_last_neg();
    if (attrs & FILE_ATTRIBUTE_DIRECTORY) {
        if (strlen(path) >= sizeof(dir)) return -W_ENAMETOOLONG;
        strcpy(dir, path);
    } else {
        /* statvfs accepts files; GetDiskFreeSpaceEx wants a
           directory, so strip the final component. */
        const char *slash = strrchr(path, '\\');
        const char *fwd = strrchr(path, '/');
        if (fwd > slash) slash = fwd;
        size_t len = slash ? (size_t)(slash - path) : 0;
        if (!len) { strcpy(dir, "."); }
        else {
            if (len >= sizeof(dir)) return -W_ENAMETOOLONG;
            memcpy(dir, path, len);
            dir[len] = 0;
            if (len == 2 && dir[1] == ':') strcpy(dir + 2, "\\");
        }
    }
    ULARGE_INTEGER avail, total, free_bytes;
    if (!GetDiskFreeSpaceExA(dir, &avail, &total, &free_bytes))
        return w_last_neg();
    if (field == 0) return (long long)total.QuadPart;
    if (field == 1)
        return (long long)(total.QuadPart - free_bytes.QuadPart);
    return (long long)avail.QuadPart;
}
static int w_is_file(const char *path) {
    DWORD attrs = GetFileAttributesA(path);
    return attrs != INVALID_FILE_ATTRIBUTES &&
           !(attrs & FILE_ATTRIBUTE_DIRECTORY);
}
static int w_which_candidate(const char *base) {
    static const char *exts[] = {"", ".exe", ".bat", ".cmd", ".com"};
    int has_ext = strrchr(base, '.') &&
                  !strchr(strrchr(base, '.'), '\\') &&
                  !strchr(strrchr(base, '.'), '/');
    char candidate[4096];
    for (size_t i = 0; i < sizeof(exts) / sizeof(exts[0]); i++) {
        if (has_ext && i) break;
        int n = snprintf(candidate, sizeof(candidate), "%s%s", base,
                         exts[i]);
        if (n < 0 || (size_t)n >= sizeof(candidate)) continue;
        if (w_is_file(candidate)) return set_out_text(candidate);
    }
    return -W_ENOENT;
}
int nx2_fs_which(const char *name) {
    if (!name || !*name) return -W_ENOENT;
    if (strchr(name, '/') || strchr(name, '\\'))
        return w_which_candidate(name);
    const char *path = getenv("PATH");
    if (!path) return -W_ENOENT;
    char base[4096];
    const char *cursor = path;
    for (;;) {
        const char *semi = strchr(cursor, ';');
        size_t dir_len = semi ? (size_t)(semi - cursor) : strlen(cursor);
        const char *dir = dir_len ? cursor : ".";
        size_t eff_len = dir_len ? dir_len : 1;
        int n = snprintf(base, sizeof(base), "%.*s\\%s", (int)eff_len,
                         dir, name);
        if (n >= 0 && (size_t)n < sizeof(base)) {
            int rc = w_which_candidate(base);
            if (rc >= 0) return rc;
        }
        if (!semi) break;
        cursor = semi + 1;
    }
    return -W_ENOENT;
}
static int w_write_staged_to(const char *path, int append) {
    if (!path) return -W_EINVAL;
    HANDLE handle = CreateFileA(path, GENERIC_WRITE, FILE_SHARE_READ,
                                NULL, OPEN_ALWAYS,
                                FILE_ATTRIBUTE_NORMAL, NULL);
    if (handle == INVALID_HANDLE_VALUE) return w_last_neg();
    if (append) {
        LARGE_INTEGER zero;
        zero.QuadPart = 0;
        if (!SetFilePointerEx(handle, zero, NULL, FILE_END)) {
            int rc = w_last_neg();
            CloseHandle(handle);
            return rc;
        }
    } else if (!SetEndOfFile(handle)) {
        int rc = w_last_neg();
        CloseHandle(handle);
        return rc;
    }
    size_t done = 0;
    int result = 0;
    while (done < stage_len) {
        DWORD want = stage_len - done > 0x40000000u
                         ? 0x40000000u
                         : (DWORD)(stage_len - done);
        DWORD wrote = 0;
        if (!WriteFile(handle, stage_buf + done, want, &wrote, NULL) ||
            !wrote) {
            result = wrote ? -W_EIO : w_last_neg();
            break;
        }
        done += wrote;
    }
    if (!CloseHandle(handle) && !result) result = w_last_neg();
    return result ? result : (int)stage_len;
}
int nx2_fs_append_staged(const char *path) {
    return w_write_staged_to(path, 1);
}
int nx2_fs_write_staged(const char *path) {
    return w_write_staged_to(path, 0);
}
/* Bulk whole-file IO directly on a String descriptor
   (Phase 8, Windows twin of posix_fs.inc; untested native). */
static int w_string_desc(long long addr, unsigned char **bytes,
                         long long *len, long long *cap) {
    if (!addr) return -W_EINVAL;
    memcpy(bytes, (const void *)(uintptr_t)addr, sizeof(*bytes));
    memcpy(len, (const char *)(uintptr_t)addr + sizeof(*bytes),
           sizeof(*len));
    memcpy(cap, (const char *)(uintptr_t)addr + 2 * sizeof(*bytes),
           sizeof(*cap));
    return 0;
}
long long nx2_fs_read(const char *path, long long limit, long long addr) {
    unsigned char *bytes; long long len, cap;
    if (!path || limit < 0 || w_string_desc(addr, &bytes, &len, &cap) ||
        cap < limit + 1 || !bytes)
        return -W_EINVAL;
    HANDLE in = CreateFileA(path, GENERIC_READ, FILE_SHARE_READ, NULL,
                            OPEN_EXISTING, FILE_ATTRIBUTE_NORMAL, NULL);
    if (in == INVALID_HANDLE_VALUE) return w_last_neg();
    long long done = 0;
    int result = 0;
    for (;;) {
        DWORD want = limit + 1 - done > 0x40000000LL
                         ? 0x40000000u
                         : (DWORD)(limit + 1 - done);
        DWORD got = 0;
        if (!ReadFile(in, bytes + done, want, &got, NULL)) {
            result = w_last_neg();
            break;
        }
        if (!got) break;
        done += got;
        if (done > limit) { result = -W_EFBIG; break; }
    }
    CloseHandle(in);
    if (result) return result;
    memcpy((char *)(uintptr_t)addr + sizeof(bytes), &done,
           sizeof(done));
    return done;
}
long long nx2_fs_write_from_addr(const char *path, long long addr) {
    unsigned char *bytes; long long len, cap;
    if (!path || w_string_desc(addr, &bytes, &len, &cap) || len < 0 ||
        (len > 0 && !bytes))
        return -W_EINVAL;
    HANDLE out = CreateFileA(path, GENERIC_WRITE, 0, NULL, CREATE_ALWAYS,
                             FILE_ATTRIBUTE_NORMAL, NULL);
    if (out == INVALID_HANDLE_VALUE) return w_last_neg();
    long long done = 0;
    int result = 0;
    while (done < len) {
        DWORD want = len - done > 0x40000000LL
                         ? 0x40000000u
                         : (DWORD)(len - done);
        DWORD wrote = 0;
        if (!WriteFile(out, bytes + done, want, &wrote, NULL) || !wrote) {
            result = wrote ? -W_EIO : w_last_neg();
            break;
        }
        done += wrote;
    }
    if (!CloseHandle(out) && !result) result = w_last_neg();
    return result ? result : done;
}

/* Streaming fd IO (0.122 tranche C, std/stream.nx; Windows
   twin of posix_fs.inc, untested native). CRT descriptors
   keep the int-fd contract; _O_BINARY is always set so no
   CRLF translation corrupts streamed bytes. One syscall
   each; buffering and short-count loops live in
   std/stream.nx. Errors are negative canonical errno. */
#include <fcntl.h>
#include <io.h>
#include <sys/stat.h>
static int w_fd_neg(void) {
    switch (errno) {
    case ENOENT: return -W_ENOENT;
    case EACCES: return -W_EACCES;
    case EBADF: return -W_EBADF;
    case EINVAL: return -W_EINVAL;
    case EMFILE: return -W_EMFILE;
    case ENFILE: return -W_ENFILE;
    case ENOSPC: return -W_ENOSPC;
    case EFBIG: return -W_EFBIG;
    case EISDIR: return -W_EISDIR;
    case ENOTDIR: return -W_ENOTDIR;
    case EEXIST: return -W_EEXIST;
    case ENOMEM: return -W_ENOMEM;
    default: return -W_EIO;
    }
}
int nx2_fd_open(const char *path, int mode) {
    int flags;
    switch (mode) {
    case 0: flags = _O_RDONLY; break;
    case 1: flags = _O_WRONLY | _O_CREAT | _O_TRUNC; break;
    case 2: flags = _O_WRONLY | _O_CREAT | _O_APPEND; break;
    case 3: flags = _O_RDWR; break;
    case 4: flags = _O_RDWR | _O_CREAT | _O_TRUNC; break;
    default: return -W_EINVAL;
    }
    flags |= _O_BINARY | _O_NOINHERIT;
    int fd = _open(path, flags, _S_IREAD | _S_IWRITE);
    return fd < 0 ? w_fd_neg() : fd;
}
long long nx2_fd_read(int fd, long long addr, long long max) {
    unsigned char *bytes; long long len, cap;
    if (max < 0 || w_string_desc(addr, &bytes, &len, &cap) ||
        cap < max || (max > 0 && !bytes))
        return -W_EINVAL;
    unsigned int want = max > 0x40000000LL
        ? 0x40000000u : (unsigned int)max;
    int n = _read(fd, bytes, want);
    if (n < 0) return w_fd_neg();
    long long done = (long long)n;
    memcpy((char *)(uintptr_t)addr + sizeof(bytes), &done,
           sizeof(done));
    return done;
}
long long nx2_fd_write(int fd, long long addr,
                       long long offset, long long count) {
    unsigned char *bytes; long long len, cap;
    if (w_string_desc(addr, &bytes, &len, &cap) || offset < 0 ||
        count < 0 || offset > len || count > len - offset ||
        (count > 0 && !bytes))
        return -W_EINVAL;
    unsigned int want = count > 0x40000000LL
        ? 0x40000000u : (unsigned int)count;
    int n = _write(fd, bytes + offset, want);
    return n < 0 ? w_fd_neg() : (long long)n;
}
long long nx2_fd_seek(int fd, long long offset, int whence) {
    int how;
    switch (whence) {
    case 0: how = SEEK_SET; break;
    case 1: how = SEEK_CUR; break;
    case 2: how = SEEK_END; break;
    default: return -W_EINVAL;
    }
    __int64 pos = _lseeki64(fd, (__int64)offset, how);
    return pos < 0 ? w_fd_neg() : (long long)pos;
}
int nx2_fd_sync(int fd) {
    return _commit(fd) ? w_fd_neg() : 0;
}
int nx2_fd_close(int fd) {
    return _close(fd) ? w_fd_neg() : 0;
}
long long nx2_fd_size(int fd) {
    struct _stati64 st;
    if (_fstati64(fd, &st)) return w_fd_neg();
    if (!(st.st_mode & _S_IFREG)) return -29; /* ESPIPE */
    return (long long)st.st_size;
}
int nx2_fd_truncate(int fd, long long size) {
    if (size < 0) return -W_EINVAL;
    /* _chsizei64 does not exist in mingw/msvcrt;
       _chsize_s returns the errno value directly. */
    int rc = _chsize_s(fd, (__int64)size);
    if (rc) { errno = rc; return w_fd_neg(); }
    return 0;
}

/* Memory-mapped files (0.122 read-only, write support
   added tranche D; std/mmap.nx; Windows twin of
   posix_fs.inc, UNTESTED native -- no mingw/Windows host
   in the gate environment, cross-check only where a
   toolchain exists). Same handle contract:
   generation*64+slot, 64 concurrent mappings, stale
   handle -EBADF, bounds and writability re-checked here
   (-30 EROFS for a read-only mapping), regular files
   only, empty file is a valid zero-length mapping.
   Writable mappings keep the file handle for
   FlushFileBuffers/resize; read-only mappings close it
   once the view exists. Errors are negative canonical
   errno. */
enum { W_MMAP_MAX = 64 };
typedef struct {
    unsigned char *ptr;
    long long len;
    HANDLE file;  /* kept open when writable, else NULL */
    int writable;
    volatile LONG used;
    int generation;
} WMmapSlot;
static WMmapSlot w_mmap_slots[W_MMAP_MAX];
static WMmapSlot *w_mmap_at(int handle) {
    if (handle < 0) return NULL;
    int slot = handle % W_MMAP_MAX;
    int generation = handle / W_MMAP_MAX;
    WMmapSlot *entry = &w_mmap_slots[slot];
    if (!InterlockedCompareExchange(&entry->used, 0, 0))
        return NULL;
    return entry->generation == generation ? entry : NULL;
}
static int w_mmap_set_size(HANDLE file, long long size) {
    LARGE_INTEGER pos;
    pos.QuadPart = size;
    if (!SetFilePointerEx(file, pos, NULL, FILE_BEGIN))
        return w_last_neg();
    if (!SetEndOfFile(file)) return w_last_neg();
    return 0;
}
static int w_mmap_map(HANDLE file, long long len,
                      int writable, unsigned char **out) {
    *out = NULL;
    if (len == 0) return 0;
    LARGE_INTEGER size;
    size.QuadPart = len;
    HANDLE mapping = CreateFileMappingA(file, NULL,
        writable ? PAGE_READWRITE : PAGE_READONLY,
        size.HighPart, size.LowPart, NULL);
    if (!mapping) return w_last_neg();
    void *view = MapViewOfFile(mapping,
        writable ? FILE_MAP_WRITE : FILE_MAP_READ, 0, 0, 0);
    int neg = view ? 0 : w_last_neg();
    CloseHandle(mapping); /* the view keeps it alive */
    if (!view) return neg;
    *out = (unsigned char *)view;
    return 0;
}
/* mode: 0 = read-only existing, 1 = read/write existing,
   2 = create-or-truncate to `size` bytes, read/write. */
int nx2_mmap_open_mode(const char *path, int mode,
                       long long size) {
    if (!path || mode < 0 || mode > 2 || size < 0)
        return -W_EINVAL;
    int writable = mode != 0;
    DWORD attrs = GetFileAttributesA(path);
    if (attrs != INVALID_FILE_ATTRIBUTES &&
            (attrs & FILE_ATTRIBUTE_DIRECTORY))
        return -W_EISDIR;
    HANDLE file = CreateFileA(path,
        writable ? GENERIC_READ | GENERIC_WRITE
                 : GENERIC_READ,
        writable ? FILE_SHARE_READ | FILE_SHARE_WRITE
                 : FILE_SHARE_READ,
        NULL, mode == 2 ? OPEN_ALWAYS : OPEN_EXISTING,
        FILE_ATTRIBUTE_NORMAL, NULL);
    if (file == INVALID_HANDLE_VALUE) return w_last_neg();
    if (GetFileType(file) != FILE_TYPE_DISK) {
        CloseHandle(file); return -W_EINVAL;
    }
    long long len;
    if (mode == 2) {
        int neg = w_mmap_set_size(file, size);
        if (neg) { CloseHandle(file); return neg; }
        len = size;
    } else {
        LARGE_INTEGER file_size;
        if (!GetFileSizeEx(file, &file_size)) {
            int neg = w_last_neg();
            CloseHandle(file); return neg;
        }
        len = (long long)file_size.QuadPart;
    }
    unsigned char *ptr = NULL;
    int neg = w_mmap_map(file, len, writable, &ptr);
    if (neg) { CloseHandle(file); return neg; }
    if (!writable) CloseHandle(file);
    for (int i = 0; i < W_MMAP_MAX; i++) {
        if (InterlockedCompareExchange(
                &w_mmap_slots[i].used, 1, 0) == 0) {
            if (w_mmap_slots[i].generation <= 0)
                w_mmap_slots[i].generation = 1;
            w_mmap_slots[i].ptr = ptr;
            w_mmap_slots[i].len = len;
            w_mmap_slots[i].file = writable ? file : NULL;
            w_mmap_slots[i].writable = writable;
            return w_mmap_slots[i].generation *
                W_MMAP_MAX + i;
        }
    }
    if (ptr) UnmapViewOfFile(ptr);
    if (writable) CloseHandle(file);
    return -W_EMFILE;
}
int nx2_mmap_open(const char *path) {
    return nx2_mmap_open_mode(path, 0, 0);
}
long long nx2_mmap_length(int handle) {
    WMmapSlot *entry = w_mmap_at(handle);
    return entry ? entry->len : -W_EBADF;
}
int nx2_mmap_byte(int handle, long long offset) {
    WMmapSlot *entry = w_mmap_at(handle);
    if (!entry) return -W_EBADF;
    if (offset < 0 || offset >= entry->len || !entry->ptr)
        return -W_EINVAL;
    return entry->ptr[offset];
}
long long nx2_mmap_copy(int handle, long long offset,
                        long long count, long long addr) {
    WMmapSlot *entry = w_mmap_at(handle);
    if (!entry) return -W_EBADF;
    unsigned char *bytes; long long len, cap;
    if (offset < 0 || count < 0 || offset > entry->len ||
        count > entry->len - offset ||
        w_string_desc(addr, &bytes, &len, &cap) ||
        cap < count || (count > 0 && !bytes) ||
        (count > 0 && !entry->ptr))
        return -W_EINVAL;
    if (count > 0) memcpy(bytes, entry->ptr + offset,
                          (size_t)count);
    memcpy((char *)(uintptr_t)addr + sizeof(bytes), &count,
           sizeof(count));
    return count;
}
long long nx2_mmap_find_byte(int handle, int needle,
                             long long start) {
    WMmapSlot *entry = w_mmap_at(handle);
    if (!entry) return -(W_EBADF + 1);
    if (start < 0 || start > entry->len)
        return -(W_EINVAL + 1);
    if (start == entry->len) return -1;
    if (!entry->ptr) return -(W_EIO + 1);
    const unsigned char *hit = memchr(
        entry->ptr + start, needle,
        (size_t)(entry->len - start));
    return hit ? (long long)(hit - entry->ptr) : -1;
}
static WMmapSlot *w_mmap_writable_at(int handle, int *neg) {
    WMmapSlot *entry = w_mmap_at(handle);
    if (!entry) { *neg = -W_EBADF; return NULL; }
    if (!entry->writable) { *neg = -30; /* EROFS */ return NULL; }
    *neg = 0;
    return entry;
}
int nx2_mmap_write_byte(int handle, long long offset,
                        int byte) {
    int neg;
    WMmapSlot *entry = w_mmap_writable_at(handle, &neg);
    if (!entry) return neg;
    if (offset < 0 || offset >= entry->len || !entry->ptr)
        return -W_EINVAL;
    entry->ptr[offset] = (unsigned char)byte;
    return 0;
}
long long nx2_mmap_write(int handle, long long offset,
                         long long addr, long long src_lo,
                         long long count) {
    int neg;
    WMmapSlot *entry = w_mmap_writable_at(handle, &neg);
    if (!entry) return neg;
    unsigned char *bytes; long long len, cap;
    if (offset < 0 || count < 0 || offset > entry->len ||
        count > entry->len - offset ||
        w_string_desc(addr, &bytes, &len, &cap) ||
        src_lo < 0 || src_lo > len || count > len - src_lo ||
        (count > 0 && (!bytes || !entry->ptr)))
        return -W_EINVAL;
    if (count > 0) memcpy(entry->ptr + offset,
                          bytes + src_lo, (size_t)count);
    return count;
}
long long nx2_mmap_fill(int handle, long long offset,
                        long long count, int byte) {
    int neg;
    WMmapSlot *entry = w_mmap_writable_at(handle, &neg);
    if (!entry) return neg;
    if (offset < 0 || count < 0 || offset > entry->len ||
        count > entry->len - offset ||
        (count > 0 && !entry->ptr))
        return -W_EINVAL;
    if (count > 0) memset(entry->ptr + offset, byte,
                          (size_t)count);
    return count;
}
int nx2_mmap_sync(int handle) {
    WMmapSlot *entry = w_mmap_at(handle);
    if (!entry) return -W_EBADF;
    if (!entry->writable) return 0;
    if (entry->ptr && entry->len > 0 &&
            !FlushViewOfFile(entry->ptr, 0))
        return w_last_neg();
    if (entry->file && !FlushFileBuffers(entry->file))
        return w_last_neg();
    return 0;
}
int nx2_mmap_resize(int handle, long long new_len) {
    int neg;
    WMmapSlot *entry = w_mmap_writable_at(handle, &neg);
    if (!entry) return neg;
    if (new_len < 0) return -W_EINVAL;
    if (new_len == entry->len) return 0;
    long long old_len = entry->len;
    if (entry->ptr) UnmapViewOfFile(entry->ptr);
    entry->ptr = NULL;
    neg = w_mmap_set_size(entry->file, new_len);
    if (!neg)
        neg = w_mmap_map(entry->file, new_len, 1,
                         &entry->ptr);
    if (!neg) { entry->len = new_len; return 0; }
    /* Roll back to the old size/mapping where possible. */
    if (!w_mmap_set_size(entry->file, old_len) &&
            !w_mmap_map(entry->file, old_len, 1,
                        &entry->ptr)) {
        entry->len = old_len;
    } else {
        entry->ptr = NULL;
        entry->len = 0;
    }
    return neg;
}
int nx2_mmap_close(int handle) {
    WMmapSlot *entry = w_mmap_at(handle);
    if (!entry) return -W_EBADF;
    unsigned char *ptr = entry->ptr;
    HANDLE file = entry->file;
    entry->ptr = NULL;
    entry->len = 0;
    entry->file = NULL;
    entry->writable = 0;
    entry->generation++;
    /* Retire the slot rather than wrap the handle space. */
    if (entry->generation < 16777216)
        InterlockedExchange(&entry->used, 0);
    int neg = 0;
    if (ptr && !UnmapViewOfFile(ptr)) neg = w_last_neg();
    if (file && !CloseHandle(file) && !neg)
        neg = w_last_neg();
    return neg;
}
