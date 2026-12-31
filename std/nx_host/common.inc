// SPDX-License-Identifier: MIT
// Host seam for the Python-named stdlib tier 2 (0.67, std/nx/*.nx).
//
// This file contains ONLY operating-system / library calls: POSIX
// sockets and DNS, OpenSSL TLS, libsqlite3, zlib deflate/inflate,
// process spawn with pipes, pthread synchronisation primitives and
// a few filesystem calls. All protocol and format logic (HTTP,
// SMTP, FTP, zip, tar, gzip framing, argparse, logging, ...) lives
// in the .nx modules; see the seam audit in STDLIB.md.
//
// Byte transfer contract (binary-safe, unlike legacy string):
//   - Input bytes are staged with nx2_stage_clear/nx2_stage_byte/
//     nx2_stage_text and consumed by the next staged operation.
//   - Output bytes land in a growable buffer read back with
//     nx2_out_len/nx2_out_byte (stderr-like data: nx2_err_*).
//   Buffers are thread-local. Functions return >=0 on success
//   (a length, count, handle or 0) and a negative errno / negative
//   library code on failure, documented per group below. Handles
//   are small integers into fixed tables; freeing a handle twice
//   or using a stale handle returns -EBADF/-EINVAL, never UB.
//
// Platform mapping: POSIX (Linux executed in tests; macOS shares
// the path but OpenSSL is absent from the Apple SDK, so the ssl
// group returns -ENOSYS there and TLS is labelled unavailable).
// Windows: every group returns -ENOSYS (cross-compile checked
// only); tier 2 is hosted POSIX in 0.67, labelled in STDLIB.md.
// Link: -lssl -lcrypto -lsqlite3 -lz -pthread (bridge, nx_host flag).
#ifndef _WIN32
#define _POSIX_C_SOURCE 200809L
#define _DEFAULT_SOURCE 1
#if defined(__linux__)
#define _GNU_SOURCE 1 /* dladdr + REG_RIP for pprof (0.91) */
#endif
#ifdef __APPLE__
#define _DARWIN_C_SOURCE 1
#endif
#endif
#include <errno.h>
#include <stdint.h>
#include <stdlib.h>
#include <string.h>

/* ---- staged input / output buffers (all platforms) ---- */
static _Thread_local unsigned char *stage_buf;
static _Thread_local size_t stage_len, stage_cap;
static _Thread_local unsigned char *out_buf;
static _Thread_local size_t out_len, out_cap;
static _Thread_local unsigned char *err_buf;
static _Thread_local size_t err_len, err_cap;

static int buf_reserve(unsigned char **buf, size_t *cap, size_t need) {
    if (need <= *cap) return 0;
    size_t next = *cap ? *cap : 4096;
    while (next < need) {
        if (next > (size_t)-1 / 2) return -1;
        next *= 2;
    }
    unsigned char *grown = realloc(*buf, next);
    if (!grown) return -1;
    *buf = grown;
    *cap = next;
    return 0;
}
static int buf_set(unsigned char **buf, size_t *len, size_t *cap,
                   const void *data, size_t n) {
    if (buf_reserve(buf, cap, n ? n : 1)) return -1;
    if (n) memcpy(*buf, data, n);
    *len = n;
    return 0;
}
static int buf_append(unsigned char **buf, size_t *len, size_t *cap,
                      const void *data, size_t n) {
    if (buf_reserve(buf, cap, *len + n + 1)) return -1;
    if (n) memcpy(*buf + *len, data, n);
    *len += n;
    return 0;
}
static int set_out(const void *data, size_t n) {
    return buf_set(&out_buf, &out_len, &out_cap, data, n) ? -ENOMEM : (int)n;
}
static int set_out_text(const char *text) {
    return set_out(text, strlen(text));
}
void nx2_stage_clear(void) { stage_len = 0; }
int nx2_stage_byte(int b) {
    unsigned char byte = (unsigned char)b;
    return buf_append(&stage_buf, &stage_len, &stage_cap, &byte, 1)
               ? -ENOMEM : (int)stage_len;
}
int nx2_stage_text(const char *text) {
    return buf_append(&stage_buf, &stage_len, &stage_cap, text, strlen(text))
               ? -ENOMEM : (int)stage_len;
}
long long nx2_stage_len(void) { return (long long)stage_len; }
/* Bulk stage (0.113): addr is addr_of(a live String binding);
   String's first and only field is bytes:Vector<unsigned char>,
   stored inline as the {ptr,len,cap} descriptor, so the bytes
   are one memcpy instead of an extern call per byte. Layout
   contract is pinned by the seam roundtrip fixture in
   tests/web_backend.py (embedded NUL + 64 KiB); if String gains
   a field before bytes that fixture fails loudly. The source
   is borrowed for the call only and never retained. */
int nx2_stage_from_addr(long long addr) {
    if (!addr) return -EINVAL;
    const unsigned char *bytes;
    long long len;
    memcpy(&bytes, (const void *)(uintptr_t)addr, sizeof(bytes));
    memcpy(&len, (const char *)(uintptr_t)addr + sizeof(bytes),
           sizeof(len));
    if (len < 0 || (len > 0 && !bytes)) return -EINVAL;
    stage_len = 0;
    if (len == 0) return 0;
    return buf_append(&stage_buf, &stage_len, &stage_cap, bytes,
                      (size_t)len)
               ? -ENOMEM
               : (int)stage_len;
}
/* Bulk out/err copy (0.113): addr is addr_of(a live String
   binding) whose capacity the caller reserved for at least
   nx2_out_len()/nx2_err_len() bytes; copies the seam buffer
   into the String descriptor and sets its length. Same layout
   contract as nx2_stage_from_addr. Returns bytes copied or
   -ENOSPC/-EINVAL; on error the String length is unchanged. */
static int copy_to_string_addr(long long addr,
                               const unsigned char *buf,
                               size_t n) {
    if (!addr) return -EINVAL;
    unsigned char *bytes;
    long long cap;
    memcpy(&bytes, (const void *)(uintptr_t)addr, sizeof(bytes));
    memcpy(&cap, (const char *)(uintptr_t)addr + 2 * sizeof(bytes),
           sizeof(cap));
    if (cap < 0 || (size_t)cap < n || (n > 0 && !bytes))
        return -ENOSPC;
    if (n) memcpy(bytes, buf, n);
    long long len = (long long)n;
    memcpy((char *)(uintptr_t)addr + sizeof(bytes), &len,
           sizeof(len));
    return (int)n;
}
int nx2_out_copy_to_addr(long long addr) {
    return copy_to_string_addr(addr, out_buf, out_len);
}
int nx2_err_copy_to_addr(long long addr) {
    return copy_to_string_addr(addr, err_buf, err_len);
}
long long nx2_out_len(void) { return (long long)out_len; }
int nx2_out_byte(long long at) {
    return at >= 0 && (size_t)at < out_len ? out_buf[at] : -1;
}
long long nx2_err_len(void) { return (long long)err_len; }
int nx2_err_byte(long long at) {
    return at >= 0 && (size_t)at < err_len ? err_buf[at] : -1;
}
int nx2_errno(void) { return errno; }

/* ---- clean-page trim (base RSS) ----
   Drop resident clean file-backed pages (text/rodata of
   the executable and its libraries, including relocation
   and symbol tables touched by BIND_NOW startup) with
   MADV_DONTNEED, plus malloc_trim for the heap top.
   Only mappings whose smaps Private_Dirty and
   Shared_Dirty are both zero are dropped, so relocated
   RELRO/data pages are never discarded; dropped pages
   refault from the file on next use. The web supervisor
   calls this after spawning workers (it never serves, so
   most of its image is dead) and each worker calls it
   before the serve loop (handler pages refault once on
   first request). Returns KiB of RSS dropped, 0 when
   NX_WEB_NO_TRIM is set, -38 off Linux. */
#if defined(__linux__)
#include <fcntl.h>
#include <malloc.h>
#include <sys/mman.h>
#include <unistd.h>
static int nx2_trim_parse_hex(const char **cursor,
                              unsigned long long *out) {
    unsigned long long value = 0;
    int digits = 0;
    while (**cursor) {
        char c = **cursor;
        int digit;
        if (c >= '0' && c <= '9') digit = c - '0';
        else if (c >= 'a' && c <= 'f') digit = c - 'a' + 10;
        else break;
        value = value * 16 + (unsigned)digit;
        (*cursor)++;
        digits++;
    }
    *out = value;
    return digits > 0;
}
long long nx2_trim_clean_pages(void) {
    if (getenv("NX_WEB_NO_TRIM")) return 0;
    malloc_trim(0);
    int fd = open("/proc/self/smaps", O_RDONLY | O_CLOEXEC);
    if (fd < 0) return -errno;
    static unsigned long long ranges[512][2];
    int range_count = 0;
    long long dropped_kb = 0;
    unsigned long long start = 0, end = 0;
    long long rss_kb = 0, private_dirty = 0, shared_dirty = 0;
    int have_mapping = 0, droppable = 0;
    char line[1024];
    size_t line_len = 0;
    char chunk[8192];
    ssize_t got;
    int done = 0;
    while (!done) {
        got = read(fd, chunk, sizeof chunk);
        if (got < 0 && errno == EINTR) continue;
        if (got <= 0) done = 1;
        for (ssize_t i = 0; i < got || (done && i == 0); i++) {
            int at_end = done && i == 0;
            char c = at_end ? '\n' : chunk[i];
            if (c != '\n') {
                if (line_len + 1 < sizeof line)
                    line[line_len++] = c;
                continue;
            }
            line[line_len] = 0;
            line_len = 0;
            const char *cursor = line;
            unsigned long long lo = 0, hi = 0;
            if (nx2_trim_parse_hex(&cursor, &lo) &&
                *cursor == '-') {
                cursor++;
                if (nx2_trim_parse_hex(&cursor, &hi) &&
                    *cursor == ' ') {
                    /* Flush the previous mapping. */
                    if (have_mapping && droppable &&
                        rss_kb > 0 && !private_dirty &&
                        !shared_dirty &&
                        range_count < 512) {
                        ranges[range_count][0] = start;
                        ranges[range_count][1] = end;
                        range_count++;
                        dropped_kb += rss_kb;
                    }
                    start = lo;
                    end = hi;
                    rss_kb = 0;
                    private_dirty = 0;
                    shared_dirty = 0;
                    have_mapping = 1;
                    /* perms at cursor+1: r--p or r-xp, and
                       a file pathname (last field, /...). */
                    const char *perms = cursor + 1;
                    droppable =
                        perms[0] == 'r' && perms[2] == '-' &&
                        perms[3] == 'p' &&
                        (perms[1] == '-' || perms[1] == 'x');
                    const char *path = strchr(perms, '/');
                    if (!path) droppable = 0;
                    if (at_end) break;
                    continue;
                }
            }
            if (have_mapping) {
                if (!strncmp(line, "Rss:", 4))
                    rss_kb = strtoll(line + 4, NULL, 10);
                else if (!strncmp(line, "Private_Dirty:", 14))
                    private_dirty =
                        strtoll(line + 14, NULL, 10);
                else if (!strncmp(line, "Shared_Dirty:", 13))
                    shared_dirty =
                        strtoll(line + 13, NULL, 10);
            }
            if (at_end) break;
        }
    }
    close(fd);
    if (have_mapping && droppable && rss_kb > 0 &&
        !private_dirty && !shared_dirty && range_count < 512) {
        ranges[range_count][0] = start;
        ranges[range_count][1] = end;
        range_count++;
        dropped_kb += rss_kb;
    }
    for (int i = 0; i < range_count; i++) {
        madvise((void *)(uintptr_t)ranges[i][0],
                (size_t)(ranges[i][1] - ranges[i][0]),
                MADV_DONTNEED);
    }
    return dropped_kb;
}
#else
long long nx2_trim_clean_pages(void) { return -38; }
#endif

/* ---- Send/Sync box + atomic handles (0.79, std/sync.nx) ----
   Platform-neutral (compiler atomics only), so this group sits
   above the _WIN32 split and works on every hosted target.
   Box/word helpers are the unsafe substrate for Rc/Arc/Mutex
   shared state; the .nx layer owns all type logic. Atomic
   handles are small ints into a fixed table, seq_cst only;
   stale ids return -EBADF (load returns 0, documented). */
long long nx2_box_alloc(long long size) {
    if (size < 1 || size > 1048576) return 0;
    return (long long)(uintptr_t)calloc(1, (size_t)size);
}
int nx2_sub_unregister(long long addr, int kind);
int nx2_box_free(long long addr) {
    /* Item 28-G: a freed state block leaves the substrate
       registry before the memory is released. */
    nx2_sub_unregister(addr, 0);
    free((void *)(uintptr_t)addr);
    return 0;
}
long long nx2_word_read(long long addr, long long offset) {
    long long value;
    memcpy(&value, (char *)(uintptr_t)addr + offset, sizeof(value));
    return value;
}
int nx2_word_write(long long addr, long long offset, long long value) {
    memcpy((char *)(uintptr_t)addr + offset, &value, sizeof(value));
    return 0;
}
long long nx2_atomic_add_addr(long long addr, long long delta) {
    return __atomic_fetch_add((long long *)(uintptr_t)addr, delta,
                              __ATOMIC_SEQ_CST);
}
enum { ATOMIC_MAX = 256 };
typedef struct { long long value; int used; } AtomicSlot;
static AtomicSlot atomic_slots[ATOMIC_MAX];
static AtomicSlot *atomic_at(int id) {
    return id >= 0 && id < ATOMIC_MAX &&
           __atomic_load_n(&atomic_slots[id].used, __ATOMIC_SEQ_CST)
               ? &atomic_slots[id] : NULL;
}
int nx2_atomic_new(long long initial) {
    for (int i = 0; i < ATOMIC_MAX; i++) {
        int expected = 0;
        if (__atomic_compare_exchange_n(&atomic_slots[i].used,
                &expected, 1, 0, __ATOMIC_SEQ_CST, __ATOMIC_SEQ_CST)) {
            __atomic_store_n(&atomic_slots[i].value, initial,
                             __ATOMIC_SEQ_CST);
            return i;
        }
    }
    return -ENOSPC;
}
long long nx2_atomic_load(int id) {
    AtomicSlot *slot = atomic_at(id);
    return slot ? __atomic_load_n(&slot->value, __ATOMIC_SEQ_CST) : 0;
}
int nx2_atomic_store(int id, long long value) {
    AtomicSlot *slot = atomic_at(id);
    if (!slot) return -EBADF;
    __atomic_store_n(&slot->value, value, __ATOMIC_SEQ_CST);
    return 0;
}
long long nx2_atomic_fetch_add(int id, long long delta) {
    AtomicSlot *slot = atomic_at(id);
    return slot ? __atomic_fetch_add(&slot->value, delta,
                                     __ATOMIC_SEQ_CST) : 0;
}
long long nx2_atomic_exchange(int id, long long value) {
    AtomicSlot *slot = atomic_at(id);
    return slot ? __atomic_exchange_n(&slot->value, value,
                                      __ATOMIC_SEQ_CST) : 0;
}
int nx2_atomic_compare_exchange(int id, long long expected,
                                long long desired) {
    AtomicSlot *slot = atomic_at(id);
    if (!slot) return -EBADF;
    long long seen = expected;
    return __atomic_compare_exchange_n(&slot->value, &seen, desired,
               0, __ATOMIC_SEQ_CST, __ATOMIC_SEQ_CST) ? 1 : 0;
}
int nx2_atomic_free(int id) {
    AtomicSlot *slot = atomic_at(id);
    if (!slot) return -EBADF;
    __atomic_store_n(&slot->used, 0, __ATOMIC_SEQ_CST);
    return 0;
}

/* ---- live context-state registry (item 5 unsafe audit) ----
   std/context.nx state blocks are raw addresses, and
   Context.from_state/CancelFunc.from_state are public
   (the language has no module-private visibility), so a
   forged address must never be dereferenced. Every state
   registers here at creation; from_state acquires through
   nx2_ctx_state_acquire, which checks liveness WITHOUT
   dereferencing the candidate and only then increments
   the refcount word (offset 0), all under the registry
   spinlock. The final release decrements and unregisters
   under the same lock, so acquire/release cannot race a
   free. A stale address whose block was freed and reused
   by a new context aliases that context (the same ABA
   label as generation-less seam handles); it cannot
   address arbitrary memory. */
static long long *ctx_state_registry;
static size_t ctx_state_count, ctx_state_cap;
static int ctx_state_lock_word;
static void ctx_state_lock(void) {
    int expected = 0;
    while (!__atomic_compare_exchange_n(&ctx_state_lock_word,
               &expected, 1, 0, __ATOMIC_SEQ_CST,
               __ATOMIC_SEQ_CST)) {
        expected = 0;
    }
}
static void ctx_state_unlock(void) {
    __atomic_store_n(&ctx_state_lock_word, 0, __ATOMIC_SEQ_CST);
}
int nx2_ctx_state_register(long long state) {
    if (!state) return -EINVAL;
    ctx_state_lock();
    for (size_t i = 0; i < ctx_state_count; i++) {
        if (ctx_state_registry[i] == state) {
            ctx_state_unlock();
            return -EEXIST;
        }
    }
    if (ctx_state_count == ctx_state_cap) {
        size_t next = ctx_state_cap ? ctx_state_cap * 2 : 64;
        long long *grown = realloc(ctx_state_registry,
                                   next * sizeof(long long));
        if (!grown) { ctx_state_unlock(); return -ENOMEM; }
        ctx_state_registry = grown;
        ctx_state_cap = next;
    }
    ctx_state_registry[ctx_state_count++] = state;
    ctx_state_unlock();
    return 0;
}
int nx2_ctx_state_acquire(long long state) {
    if (!state) return -EINVAL;
    ctx_state_lock();
    for (size_t i = 0; i < ctx_state_count; i++) {
        if (ctx_state_registry[i] == state) {
            __atomic_fetch_add((long long *)(uintptr_t)state, 1,
                               __ATOMIC_SEQ_CST);
            ctx_state_unlock();
            return 0;
        }
    }
    ctx_state_unlock();
    return -EBADF;
}
/* Decrement the refcount; returns the previous count, or
   -EBADF when the state is not registered (never
   dereferenced in that case). On the final release the
   state is unregistered before the caller frees it. */
long long nx2_ctx_state_release(long long state) {
    if (!state) return -EINVAL;
    ctx_state_lock();
    for (size_t i = 0; i < ctx_state_count; i++) {
        if (ctx_state_registry[i] == state) {
            long long old = __atomic_fetch_add(
                (long long *)(uintptr_t)state, -1,
                __ATOMIC_SEQ_CST);
            if (old == 1) {
                ctx_state_registry[i] =
                    ctx_state_registry[--ctx_state_count];
            }
            ctx_state_unlock();
            return old;
        }
    }
    ctx_state_unlock();
    return -EBADF;
}

/* ---- substrate registry (item 28-G security audit) ----
   The language has no module-private visibility, so the
   raw-pointer substrate helpers in std/sync.nx,
   std/context.nx and std/async.nx (synci_/ctxi_ word and
   box access, async payload slots) are callable from safe
   code. Before this registry, synci_word(4096,0) from safe
   code segfaulted and synci_set_word was an arbitrary
   write; box fabrication was same-size type confusion.
   Every state/box/payload allocation now registers here
   with its size, kind and (for boxes/payloads) a per-type
   tag (address of a per-instantiation static, the channel
   tag mechanism). The .nx wrappers validate through
   nx2_sub_check / nx2_sub_claim before dereferencing and
   panic on a forged, stale, out-of-bounds or wrong-type
   address, which is never dereferenced here. A stale
   address reused by a new registered allocation aliases
   that allocation (the generation-less ABA label used by
   the context registry above); it cannot address arbitrary
   memory. Open-addressing hash so the word-access hot path
   stays O(1); one spinlock, held only for table probes. */
enum Nx2SubKind { NX2_SUB_STATE = 0, NX2_SUB_BOX = 1,
                  NX2_SUB_PAYLOAD = 2 };
typedef struct {
    long long addr;
    long long size;
    long long tag;
    int kind;
    int claimed;
    int used;
    int tomb;
} Nx2SubEntry;
static Nx2SubEntry *nx2_sub_table;
static size_t nx2_sub_cap, nx2_sub_count;
static int nx2_sub_lock_word;
static void nx2_sub_lock(void) {
    int expected = 0;
    while (!__atomic_compare_exchange_n(&nx2_sub_lock_word,
               &expected, 1, 0, __ATOMIC_SEQ_CST,
               __ATOMIC_SEQ_CST)) {
        expected = 0;
    }
}
static void nx2_sub_unlock(void) {
    __atomic_store_n(&nx2_sub_lock_word, 0, __ATOMIC_SEQ_CST);
}
static size_t nx2_sub_hash(long long addr, int kind) {
    unsigned long long x = (unsigned long long)addr;
    x ^= x >> 33; x *= 0xff51afd7ed558ccdULL;
    x ^= x >> 33; x *= 0xc4ceb9fe1a85ec53ULL;
    x ^= x >> 33;
    return (size_t)(x + (unsigned long long)kind * 0x9e3779b9ULL);
}
/* Caller holds the lock. Returns slot index or (size_t)-1. */
static size_t nx2_sub_find(long long addr, int kind) {
    if (!nx2_sub_cap) return (size_t)-1;
    size_t mask = nx2_sub_cap - 1;
    size_t i = nx2_sub_hash(addr, kind) & mask;
    for (size_t probe = 0; probe < nx2_sub_cap; probe++) {
        Nx2SubEntry *e = &nx2_sub_table[(i + probe) & mask];
        if (e->used && e->addr == addr && e->kind == kind)
            return (i + probe) & mask;
        if (!e->used && !e->tomb) return (size_t)-1;
    }
    return (size_t)-1;
}
static int nx2_sub_grow(void) {
    size_t next = nx2_sub_cap ? nx2_sub_cap * 2 : 1024;
    Nx2SubEntry *fresh = calloc(next, sizeof(Nx2SubEntry));
    if (!fresh) return -ENOMEM;
    Nx2SubEntry *old = nx2_sub_table;
    size_t old_cap = nx2_sub_cap;
    nx2_sub_table = fresh;
    nx2_sub_cap = next;
    nx2_sub_count = 0;
    for (size_t i = 0; i < old_cap; i++) {
        if (!old[i].used) continue;
        size_t mask = next - 1;
        size_t at = nx2_sub_hash(old[i].addr, old[i].kind) & mask;
        while (fresh[at].used) at = (at + 1) & mask;
        fresh[at] = old[i];
        nx2_sub_count++;
    }
    free(old);
    return 0;
}
int nx2_sub_register(long long addr, long long size,
                     long long tag, int kind) {
    if (!addr || size < 0 || kind < 0 || kind > 2)
        return -EINVAL;
    nx2_sub_lock();
    size_t at = nx2_sub_find(addr, kind);
    if (at != (size_t)-1) {
        /* Fresh allocation reusing a stale address: the new
           registration replaces the stale entry. A live
           allocation cannot share its address, so this can
           never reset another live object's claim. */
        nx2_sub_table[at].size = size;
        nx2_sub_table[at].tag = tag;
        nx2_sub_table[at].claimed = 0;
        nx2_sub_unlock();
        return 0;
    }
    if (!nx2_sub_cap || (nx2_sub_count + 1) * 10 > nx2_sub_cap * 7) {
        int rc = nx2_sub_grow();
        if (rc) { nx2_sub_unlock(); return rc; }
    }
    size_t mask = nx2_sub_cap - 1;
    size_t i = nx2_sub_hash(addr, kind) & mask;
    while (nx2_sub_table[i].used) i = (i + 1) & mask;
    nx2_sub_table[i].addr = addr;
    nx2_sub_table[i].size = size;
    nx2_sub_table[i].tag = tag;
    nx2_sub_table[i].kind = kind;
    nx2_sub_table[i].claimed = 0;
    nx2_sub_table[i].used = 1;
    nx2_sub_table[i].tomb = 0;
    nx2_sub_count++;
    nx2_sub_unlock();
    return 0;
}
int nx2_sub_check(long long addr, long long offset, int kind) {
    if (!addr || offset < 0) return -EINVAL;
    nx2_sub_lock();
    size_t at = nx2_sub_find(addr, kind);
    int ok = at != (size_t)-1
        && offset <= nx2_sub_table[at].size - 8;
    nx2_sub_unlock();
    return ok ? 0 : -EBADF;
}
int nx2_sub_unregister(long long addr, int kind) {
    if (!addr) return -EINVAL;
    nx2_sub_lock();
    size_t at = nx2_sub_find(addr, kind);
    if (at == (size_t)-1) { nx2_sub_unlock(); return -EBADF; }
    nx2_sub_table[at].used = 0;
    nx2_sub_table[at].tomb = 1;
    nx2_sub_table[at].claimed = 0;
    nx2_sub_count--;
    nx2_sub_unlock();
    return 0;
}
/* Claim a box/payload for fabrication as type `tag`:
   registered, right kind, tag match, not already claimed
   (double fabrication would double-own the storage). */
int nx2_sub_claim(long long addr, long long tag, int kind) {
    if (!addr) return -EINVAL;
    nx2_sub_lock();
    size_t at = nx2_sub_find(addr, kind);
    if (at == (size_t)-1 || nx2_sub_table[at].tag != tag
            || nx2_sub_table[at].claimed) {
        nx2_sub_unlock();
        return -EBADF;
    }
    nx2_sub_table[at].claimed = 1;
    nx2_sub_unlock();
    return 0;
}
int nx2_sub_unclaim(long long addr, long long tag, int kind) {
    if (!addr) return -EINVAL;
    nx2_sub_lock();
    size_t at = nx2_sub_find(addr, kind);
    if (at == (size_t)-1 || nx2_sub_table[at].tag != tag
            || !nx2_sub_table[at].claimed) {
        nx2_sub_unlock();
        return -EBADF;
    }
    nx2_sub_table[at].claimed = 0;
    nx2_sub_unlock();
    return 0;
}
