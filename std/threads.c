// SPDX-License-Identifier: MIT
// Hosted worker groups. The caller owns the callback until all joins finish.
//
// Platform mapping (P2 item 4): POSIX (Linux, macOS) uses pthread;
// Windows uses CreateThread/WaitForSingleObject for workers and
// CRITICAL_SECTION for locks. CRITICAL_SECTION is recursive, so the
// POSIX PTHREAD_MUTEX_ERRORCHECK contract (relock or unlock-by-other
// aborts) is emulated with an owner-thread check under the section.
#ifdef _WIN32
#include <windows.h>
#include <errno.h>
#include <stdlib.h>

enum { MAX_WORKERS = 256, LOCK_COUNT = 64 };
typedef void (*Worker)(int);
typedef struct {
    HANDLE id;
    Worker worker;
    int index;
} Job;

static DWORD WINAPI run(void *arg) {
    Job *job = arg;
    job->worker(job->index);
    return 0;
}

int nix_parallel(int count, Worker worker) {
    if (count <= 0 || count > MAX_WORKERS || !worker) return EINVAL;
    Job *jobs = calloc((size_t)count, sizeof *jobs);
    if (!jobs) return ENOMEM;
    int started = 0, error = 0;
    for (; started < count; started++) {
        jobs[started].worker = worker;
        jobs[started].index = started;
        jobs[started].id = CreateThread(NULL, 0, run, &jobs[started], 0, NULL);
        if (!jobs[started].id) { error = ENOMEM; break; }
    }
    for (int i = 0; i < started; i++) {
        // Returning with a live callback would invalidate jobs and program data.
        if (WaitForSingleObject(jobs[i].id, INFINITE) != WAIT_OBJECT_0) abort();
        CloseHandle(jobs[i].id);
    }
    free(jobs);
    return error;
}

static INIT_ONCE once = INIT_ONCE_STATIC_INIT;
static CRITICAL_SECTION locks[LOCK_COUNT];
static DWORD owners[LOCK_COUNT];
static BOOL CALLBACK init_locks(PINIT_ONCE o, PVOID param, PVOID *ctx) {
    (void)o; (void)param; (void)ctx;
    for (int i = 0; i < LOCK_COUNT; i++) InitializeCriticalSection(&locks[i]);
    return TRUE;
}
static int at(int slot) {
    if (slot < 0 || slot >= LOCK_COUNT ||
        !InitOnceExecuteOnce(&once, init_locks, NULL, NULL)) abort();
    return slot;
}
void nix_lock(int slot) {
    slot = at(slot);
    EnterCriticalSection(&locks[slot]);
    if (owners[slot] == GetCurrentThreadId()) abort(); /* errorcheck: relock */
    owners[slot] = GetCurrentThreadId();
}
void nix_unlock(int slot) {
    slot = at(slot);
    if (owners[slot] != GetCurrentThreadId()) abort(); /* errorcheck: not owner */
    owners[slot] = 0;
    LeaveCriticalSection(&locks[slot]);
}
int nix_try_lock(int slot) {
    slot = at(slot);
    if (!TryEnterCriticalSection(&locks[slot])) return 0;
    if (owners[slot] == GetCurrentThreadId()) abort();
    owners[slot] = GetCurrentThreadId();
    return 1;
}
void nix_yield(void) { SwitchToThread(); }
#else
#define _POSIX_C_SOURCE 200809L
#include <pthread.h>
#include <errno.h>
#include <stdlib.h>
#include <sched.h>

enum { MAX_WORKERS = 256, LOCK_COUNT = 64 };
typedef void (*Worker)(int);
typedef struct {
    pthread_t id;
    Worker worker;
    int index;
} Job;

static void *run(void *arg) {
    Job *job = arg;
    job->worker(job->index);
    return NULL;
}

int nix_parallel(int count, Worker worker) {
    if (count <= 0 || count > MAX_WORKERS || !worker) return EINVAL;
    Job *jobs = calloc((size_t)count, sizeof *jobs);
    if (!jobs) return ENOMEM;
    int started = 0, error = 0;
    for (; started < count; started++) {
        jobs[started].worker = worker;
        jobs[started].index = started;
        error = pthread_create(&jobs[started].id, NULL, run, &jobs[started]);
        if (error) break;
    }
    for (int i = 0; i < started; i++) {
        // Returning with a live callback would invalidate jobs and program data.
        if (pthread_join(jobs[i].id, NULL)) abort();
    }
    free(jobs);
    return error;
}

static pthread_once_t once = PTHREAD_ONCE_INIT;
static pthread_mutex_t locks[LOCK_COUNT];
static void init_locks(void) {
    pthread_mutexattr_t attr;
    if (pthread_mutexattr_init(&attr) ||
        pthread_mutexattr_settype(&attr, PTHREAD_MUTEX_ERRORCHECK)) abort();
    for (int i = 0; i < LOCK_COUNT; i++)
        if (pthread_mutex_init(&locks[i], &attr)) abort();
    if (pthread_mutexattr_destroy(&attr)) abort();
}
static pthread_mutex_t *at(int slot) {
    if (slot < 0 || slot >= LOCK_COUNT || pthread_once(&once, init_locks)) abort();
    return &locks[slot];
}
void nix_lock(int slot) { if (pthread_mutex_lock(at(slot))) abort(); }
void nix_unlock(int slot) { if (pthread_mutex_unlock(at(slot))) abort(); }
int nix_try_lock(int slot) {
    int status = pthread_mutex_trylock(at(slot));
    if (status == EBUSY) return 0;
    if (status) abort();
    return 1;
}
void nix_yield(void) { sched_yield(); }
#endif
