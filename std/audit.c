// SPDX-License-Identifier: MIT
// Debug-only hosted allocator. Track requested payload bytes, excluding metadata.
// Lock mapping (P2 item 4): pthread mutex/once on POSIX (Linux, macOS),
// SRWLOCK + InitOnceExecuteOnce on Windows.
#include "allocator.h"
#include <errno.h>
#ifdef _WIN32
#include <windows.h>
static SRWLOCK audit_lock = SRWLOCK_INIT;
static INIT_ONCE audit_once = INIT_ONCE_STATIC_INIT;
static void audit_lock_take(void) { AcquireSRWLockExclusive(&audit_lock); }
static void audit_lock_drop(void) { ReleaseSRWLockExclusive(&audit_lock); }
#else
#include <pthread.h>
static pthread_once_t audit_once = PTHREAD_ONCE_INIT;
static pthread_mutex_t audit_lock = PTHREAD_MUTEX_INITIALIZER;
static void audit_lock_take(void) { pthread_mutex_lock(&audit_lock); }
static void audit_lock_drop(void) { pthread_mutex_unlock(&audit_lock); }
#endif
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

typedef struct Entry {
    void *ptr;
    size_t bytes, id;
    struct Entry *next;
} Entry;

static Entry *head;
static size_t blocks, live, peak, limit = SIZE_MAX;
static size_t fail_at, allocations;

static void fail(const char *message) {
    fprintf(stderr, "Nox heap audit: %s\n", message);
    abort();
}

// The prefix retains malloc alignment. Quarantine storage and guards
// are debug metadata and do not count against the requested-byte limit.
enum { GUARD = sizeof(max_align_t), RETAIN = 16, MAX_RETAINED = 65536 };
static Entry *retired[RETAIN];
static size_t cursor, serial;

static void damage(Entry *e, const char *what) {
    fprintf(stderr, "Nox heap audit: allocation #%zu (%zu bytes) %s\n", e->id, e->bytes, what);
    abort();
}

static void check_edges(Entry *e) {
    unsigned char *p = e->ptr;
    for (size_t i = 0; i < GUARD; ++i) {
        if ((p - GUARD)[i] != 0xa5) damage(e, "buffer underrun");
        if (p[e->bytes + i] != 0x5a) damage(e, "buffer overrun");
    }
}

static unsigned char *guarded(size_t bytes) {
    if (bytes > SIZE_MAX - 2 * GUARD) fail("allocation size overflow");
    unsigned char *raw = calloc(1, bytes + 2 * GUARD);
    if (!raw) fail("out of memory");
    memset(raw, 0xa5, GUARD);
    memset(raw + GUARD + bytes, 0x5a, GUARD);
    return raw + GUARD;
}

static void discard(Entry *e) {
    if (!e) return;
    check_edges(e);
    unsigned char *p = e->ptr;
    for (size_t i = 0; i < e->bytes; ++i)
        if (p[i] != 0xdd) damage(e, "write after free");
    free(p - GUARD);
    free(e);
}

static void retire(Entry *e) {
    if (e->bytes > MAX_RETAINED) {
        free((unsigned char *)e->ptr - GUARD);
        free(e);
        return;
    }
    memset(e->ptr, 0xdd, e->bytes);
    discard(retired[cursor]);
    retired[cursor] = e;
    cursor = (cursor + 1) % RETAIN;
}

static void report(void) {
    audit_lock_take();
    fprintf(stderr, "Nox heap audit: %zu live blocks, %zu live bytes, %zu peak bytes\n",
            blocks, live, peak);
    for (size_t i = 0; i < RETAIN; ++i) discard(retired[i]);
    for (Entry *e = head; e; e = e->next) {
        check_edges(e);
        fprintf(stderr, "Nox heap audit: leaked allocation #%zu (%zu bytes)\n", e->id, e->bytes);
    }
    if (blocks) fail("leak detected");
    audit_lock_drop();
}

static void init(void) {
    const char *s = getenv("NIX_HEAP_LIMIT");
    if (s) {
        if (!*s) fail("invalid NIX_HEAP_LIMIT");
        for (const char *p = s; *p; ++p)
            if (*p < '0' || *p > '9') fail("invalid NIX_HEAP_LIMIT");
        errno = 0;
        unsigned long long n = strtoull(s, NULL, 10);
        if (errno || n > SIZE_MAX) fail("invalid NIX_HEAP_LIMIT");
        limit = (size_t)n;
    }
    const char *f = getenv("NIX_HEAP_FAIL_AT");
    if (f) {
        if (!*f) fail("invalid NIX_HEAP_FAIL_AT");
        for (const char *p = f; *p; ++p)
            if (*p < '0' || *p > '9') fail("invalid NIX_HEAP_FAIL_AT");
        errno = 0;
        unsigned long long n = strtoull(f, NULL, 10);
        if (errno || n > SIZE_MAX) fail("invalid NIX_HEAP_FAIL_AT");
        fail_at = (size_t)n;
    }
    if (atexit(report)) fail("cannot register exit check");
}

static Entry **locate(void *ptr) {
    Entry **slot = &head;
    while (*slot && (*slot)->ptr != ptr) slot = &(*slot)->next;
    if (!*slot) fail("invalid or already freed pointer");
    return slot;
}

static void account(size_t previous, size_t bytes) {
    live -= previous;
    if (bytes > limit - live) fail("heap limit exceeded");
    live += bytes;
    if (live > peak) peak = live;
}

#ifdef _WIN32
static BOOL CALLBACK init_once(PINIT_ONCE o, PVOID param, PVOID *ctx) {
    (void)o; (void)param; (void)ctx; init(); return TRUE;
}
#endif
void *nix_rt_calloc(size_t count, size_t width) {
#ifdef _WIN32
    if (!InitOnceExecuteOnce(&audit_once, init_once, NULL, NULL)) fail("once init failed");
#else
    pthread_once(&audit_once, init);
#endif
    audit_lock_take();
    size_t serial_no = ++allocations;
    audit_lock_drop();
    if (fail_at && serial_no == fail_at) return NULL;
    if (width && count > SIZE_MAX / width) fail("allocation size overflow");
    audit_lock_take();
    size_t bytes = count * width;
    account(0, bytes);
    Entry *e = malloc(sizeof *e);
    void *ptr = guarded(bytes);
    if (!e || !ptr) fail("out of memory");
    *e = (Entry){ptr, bytes, ++serial, head};
    head = e;
    ++blocks;
    audit_lock_drop();
    return ptr;
}

void nix_rt_free(void *ptr) {
    if (!ptr) return;
    audit_lock_take();
    Entry **slot = locate(ptr);
    Entry *e = *slot;
    check_edges(e);
    *slot = e->next;
    live -= e->bytes;
    --blocks;
    retire(e);
    audit_lock_drop();
}

void *nix_rt_realloc(void *ptr, size_t bytes) {
    if (!ptr) return nix_rt_calloc(1, bytes);
    if (!bytes) { nix_rt_free(ptr); return NULL; }
    audit_lock_take();
    if (fail_at && ++allocations == fail_at) {
        // C realloc failure contract: old block stays live and owned.
        audit_lock_drop();
        return NULL;
    }
    Entry **slot = locate(ptr);
    Entry *e = *slot;
    check_edges(e);
    account(e->bytes, bytes);
    // Always relocate in debug mode so a stale alias cannot silently
    // keep writing into a resized allocation.
    void *next = guarded(bytes);
    memcpy(next, ptr, bytes < e->bytes ? bytes : e->bytes);
    Entry *replacement = malloc(sizeof *replacement);
    if (!replacement) fail("out of memory");
    *replacement = (Entry){next, bytes, e->id, e->next};
    *slot = replacement;
    retire(e);
    audit_lock_drop();
    return next;
}
