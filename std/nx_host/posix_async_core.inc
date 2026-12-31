/* SPDX-License-Identifier: MIT */
/* nx_host.c fragment (0.115 split): posix_async_core, before posix_fs_async.inc.
   ---- M:N async scheduler (0.115, extends 0.78 fibers) ----
   Tasks are stackful fibers (mmap stack + guard page, asm
   callee-saved switch on x86_64 Linux, ucontext elsewhere)
   over OS worker threads: the run()/join caller is worker
   0, plus workers-1 spawned threads (default 1 = exact
   0.78 cooperative FIFO; async_set_workers(n) or
   NX_ASYNC_WORKERS opts into parallelism). Each worker has
   a local run deque; external spawns/wakes go to a global
   queue; an idle worker steals half (<=32) of the busiest
   peer deque. Spawn is legal from any task or OS thread.
   0.119 sharding: per-deque queue locks, atomic-published
   task/channel registries, per-worker task-record arenas
   and stack caches, per-channel locks. as_lock guards only
   scheduler slow path/timer/epoll/sleep/fd state and is
   never held across a switch or user code. Lock order:
   as_lock -> channel -> join -> queue; channel/join fast
   paths never acquire as_lock while holding theirs (idle
   signalling is deferred until after release). Channel
   claim/park (rendezvous and buffered), select and join
   registration run under the channel/join lock only; a
   parking task direct-switches to the front ready task
   (usually its woken partner) and a finishing task to its
   joiner, instead of round-tripping the scheduler
   (posix_async_spawn.inc). Switch-out bookkeeping moves
   to the receiving side (direct_from), so the pending-wake
   claim protocol is unchanged. Direct chains are bounded
   (64 hops, 8 with timer/global work).
   Parked-stack copying (0.122, x86_64 asm switch only):
   above 8192 live tasks, a shallow parked task (used
   stack <= 2048 bytes, park reason not channel-send,
   whose payload slot lives in the sender frame) has its
   used stack copied to the heap by the receiving side's
   bookkeeping and its stack pages returned with
   MADV_DONTNEED, so a parked task costs the copy instead
   of a resident 4 KiB page (the floor without copying).
   The virtual stack slot is retained and the copy is
   restored to the same address on dispatch (scheduler or
   direct switch), so stack pointers stay valid across
   the park; dereferencing one while copied out faults
   the page back zeroed (unsafe addr_of escapes across a
   park are UB, as documented). Copy-out runs under the
   join lock after switch-out bookkeeping settles with no
   wake claimed, so a wake either precedes it (no copy)
   or blocks on the join lock and dispatches only after
   the copy is published. Opt out with
   async_set_stack_copy(false) / NX_ASYNC_STACK_COPY=0.
   Channel-send parks, deep stacks, small live counts and
   ucontext targets never copy (labelled).
   Preemption (default on, quantum 10 ms, x86_64/aarch64
   Linux): a timer thread SIGURGs a worker whose task ran
   past its quantum while other work is ready or a timer
   expired. The handler switches to the scheduler ONLY when
   the interrupted PC is in compiler-generated code, so
   seam/libc critical sections are never preempted
   mid-operation; the tick retries 1 ms later. The
   generated-code range comes from the program's own ELF
   section headers: the backend emits executable functions
   in .text.nixgen.* sections and the bridge groups them
   into one .nixgen output section, which survives -s and
   -O2 internalization/inlining (formal campaign B2: the
   previous mini_* symtab scan found no symbols at -O2, so
   preemption silently reported -ENOSYS in the default
   build). Binaries linked without that script fall back
   to the mini_* symtab scan; with neither, preemption
   reports unavailable (-ENOSYS, enabled()==0), tasks
   cooperative, labelled, never faked.
   FFI/extern C is likewise not preempted (like Go cgo).
   Cancellation is cooperative (observed at await points);
   preemption bounds starvation, it does not kill a task
   ignoring cancellation. Panic/guard fault in a task kills
   the process (task id/name in message). Linux only;
   Windows/macOS -ENOSYS stubs, never a thread-per-task
   fake. Park/wake codes: 0 ready, 1 cancelled, 2 timeout,
   3 closed, 4 would block, 6 direct rendezvous transfer. */
#if defined(__linux__)
#include <stdint.h>
/* Atomics via compiler builtins on plain integers: the
   bundled musl sysroot has no stdatomic.h, and __atomic_*
   is understood by TSan and every target compiler. All
   accesses to these fields go through these macros. */
#define atomic_load(p) __atomic_load_n((p), __ATOMIC_ACQUIRE)
#define atomic_store(p, v) \
    __atomic_store_n((p), (v), __ATOMIC_RELEASE)
#define atomic_fetch_add(p, v) \
    __atomic_fetch_add((p), (v), __ATOMIC_ACQ_REL)
#define atomic_exchange(p, v) \
    __atomic_exchange_n((p), (v), __ATOMIC_ACQ_REL)
#define atomic_cas(p, expect, v) \
    __atomic_compare_exchange_n((p), (expect), (v), 0, \
        __ATOMIC_ACQ_REL, __ATOMIC_ACQUIRE)
/* Hot-path spinlocks (queue/channel/stack): short, never
   block/switch; yield after a bounded spin. TSan
   annotations model seam synchronization under --race. */
#if defined(__GNUC__) || defined(__clang__)
__attribute__((weak)) extern void __tsan_acquire(void *);
__attribute__((weak)) extern void __tsan_release(void *);
static void as_tsan_acquire(void *addr) {
    if (__tsan_acquire) __tsan_acquire(addr);
}
static void as_tsan_release(void *addr) {
    if (__tsan_release) __tsan_release(addr);
}
__attribute__((weak)) extern void *__tsan_create_fiber(unsigned);
__attribute__((weak)) extern void __tsan_destroy_fiber(void *);
__attribute__((weak)) extern void __tsan_switch_to_fiber(void *, unsigned);
__attribute__((weak)) extern void *__tsan_get_current_fiber(void);
#else
static void as_tsan_acquire(void *addr) { (void)addr; }
static void as_tsan_release(void *addr) { (void)addr; }
#endif
/* TSan fiber per task/scheduler (item 28C): migrating stackful
   tasks switch TSan fiber at each switch (else shadow-stack frames
   interleave, corrupting TSan: p4/p5 hang). no_sync flag below. */
static void as_tsan_fiber_switch(void **slot) {
#if defined(__GNUC__) || defined(__clang__)
    if (!__tsan_switch_to_fiber || !slot) return;
    if (!*slot) *slot = __tsan_create_fiber(0);
    if (*slot) __tsan_switch_to_fiber(*slot, 1);
#else
    (void)slot;
#endif
}
static void as_tsan_fiber_capture(void **slot) {
#if defined(__GNUC__) || defined(__clang__)
    if (__tsan_get_current_fiber && slot && !*slot) *slot =
        __tsan_get_current_fiber();
#else
    (void)slot;
#endif
}
static void as_tsan_fiber_destroy(void **slot) {
#if defined(__GNUC__) || defined(__clang__)
    if (__tsan_destroy_fiber && slot && *slot) {
        __tsan_destroy_fiber(*slot); *slot = NULL;
    }
#else
    (void)slot;
#endif
}
static void as_spin_lock(int *lock) {
    int spins = 0;
    for (;;) {
        int expect = 0;
        if (atomic_cas(lock, &expect, 1)) {
            as_tsan_acquire(lock); return;
        }
        if (++spins >= 1000) { sched_yield(); spins = 0; }
    }
}
static void as_spin_unlock(int *lock) {
    as_tsan_release(lock);
    atomic_store(lock, 0);
}
#include <signal.h>
/* Preemption needs siginfo_t/pthread_kill, absent from
   bundled-libc headers: unavailable there, cooperative. */
#if (defined(__x86_64__) || defined(__aarch64__)) && \
    !defined(_NIX_LIBC_H)
#define AS_PREEMPT_AVAILABLE 1
#endif
#include <sys/epoll.h>
#include <sys/mman.h>
#if defined(__x86_64__)
#define AS_ASM_SWITCH 1
typedef struct { void *rsp; } Nx2Ctx;
void nx2_async_switch_asm(void **from_rsp, void *to_rsp);
__asm__(
    ".text\n"
    ".globl nx2_async_switch_asm\n"
    ".type nx2_async_switch_asm,@function\n"
    "nx2_async_switch_asm:\n"
    "    push %rbx\n"
    "    push %rbp\n"
    "    push %r12\n"
    "    push %r13\n"
    "    push %r14\n"
    "    push %r15\n"
    "    mov %rsp,(%rdi)\n"
    "    mov %rsi,%rsp\n"
    "    pop %r15\n"
    "    pop %r14\n"
    "    pop %r13\n"
    "    pop %r12\n"
    "    pop %rbp\n"
    "    pop %rbx\n"
    "    ret\n"
    ".size nx2_async_switch_asm,.-nx2_async_switch_asm\n");
#else
#include <ucontext.h>
typedef ucontext_t Nx2Ctx;
#endif

typedef void (*Nx2AsyncCall)(long long);
typedef long long (*Nx2AsyncCallResult)(long long);
enum { AS_READY = 0, AS_RUNNING = 1, AS_PARKED = 2, AS_DONE = 3 };
enum { AP_NONE = 0, AP_SLEEP, AP_CHAN_SEND, AP_CHAN_RECV,
       AP_SELECT, AP_JOIN, AP_FD };
typedef struct { long long task; long long seq; } Nx2Waiter;
typedef struct {
    Nx2Waiter *items; size_t head, len, cap;
    long long live_entries; /* atomic mirror of len-head */
} Nx2WaitQueue;
/* Ring deque: cap is a power of two, head/len under the
   owning queue lock, len also read atomically as a hint. */
typedef struct {
    long long *items; size_t head, len, cap;
} Nx2Deque;
/* Cold per-task data (name + profiler park frames +
   copied-out parked stack), allocated only for
   named/profiled/stack-copied tasks: keeping it out of
   the record cuts parked RAM (472 -> 224 bytes). Record
   and cold block are never freed (stale handle semantics);
   the stack-copy buffer is freed on copy-in. */
typedef struct {
    char name[64];
    uintptr_t park_frames[16];
    void *stack_copy; /* heap copy of [rsp, stack top) */
    int stack_copy_len;
} Nx2TaskCold;
typedef struct {
    int state, started, cancel_requested, finished_cancelled;
    int has_result, own, park_reason, park_result;
    int queued, park_depth, total_park_ms, park_count;
    /* Park switch handshake: 0 none, 1 switching out,
       2 wake pending (park_result set before the CAS). */
    int switch_state, join_spin;
    int name_len; /* atomic; 0 = unnamed fast path */
    int stack_from_arena, stack_bytes, last_pipe_write;
    long long park_chan, park_seq, park_addr, deadline_ms;
    long long result, call, cleanup, env, ctx_state;
    long long park_since_ms, park_since_ns, run_gen;
    void *stack_base; /* map bytes = stack_bytes + page */
    Nx2Ctx ctx;
    Nx2Waiter *joiners; /* task+park seq, validated */
    long long *select_ids; void *tsan_fiber;
    Nx2TaskCold *cold; /* atomic publish, see above */
    int joiners_len, joiners_cap;
    int select_len, select_cap;
    int lock_pins; /* seam locks held: no migration */

} Nx2Task;
static Nx2TaskCold *as_task_cold(Nx2Task *task, int create) {
    Nx2TaskCold *cold = atomic_load(&task->cold);
    if (!cold && create) {
        cold = calloc(1, sizeof(Nx2TaskCold));
        if (cold) {
            Nx2TaskCold *expect = NULL;
            if (!atomic_cas(&task->cold, &expect, cold)) {
                free(cold);
                cold = expect;
            }
        }
    }
    return cold;
}
static void as_free_stack(Nx2Task *task);
static void as_stack_maybe_copy_out(Nx2Task *task);
static void as_stack_copy_in(Nx2Task *task);
static int as_park_direct_switch(Nx2Task *task, int reason);
static void as_task_complete_switch(Nx2Task *task);
typedef struct {
    int used, closed;
    int waiters; /* buffered waiter entries, chan lock */
    long long capacity, payload_size, payload_tag, head, count;
    unsigned char *ring;
    Nx2WaitQueue senders, receivers, selectors;
    int lock; /* spinlock */
} Nx2Chan;
#define AS_MAX_WORKERS 64
typedef struct {
    int index, active, idle;
    pthread_t thread;
    void *tsan_fiber; /* scheduler TSan fiber (captured) */
    Nx2Ctx sched_ctx;
    Nx2Deque local;
    int queue_lock; /* spinlock */
    long long local_picks;
    /* Per-worker pools (owner thread only, no lock):
       task-record arena bump + finished-stack cache. */
    void *arena_next, *arena_end;
    struct Nx2StackEntry {
        void *base; size_t map_bytes;
        long long stack_bytes; int from_arena;
    } stack_cache[32];
    int stack_cache_len;
    long long current;
    /* Direct handoff: switcher still needing switch-out
       bookkeeping (-1 none), currently dispatched task +
       generation (run_one bookkeeping target after a
       direct chain), consecutive direct-hop count. */
    long long direct_from, dispatch_id, dispatch_gen;
    int direct_hops;
    long long quantum_deadline_ns;
    int preempt_pending;
    long long preempted_id, tasks_run, steals, stolen;
    long long preemptions;
} Nx2Worker;

static pthread_mutex_t as_lock = PTHREAD_MUTEX_INITIALIZER;
static pthread_cond_t as_cond;
static int as_cond_ready;
/* Atomic-published registries (growth leaks old table):
   spawn/channel lookup needs no scheduler lock. */
typedef struct { void **slots; size_t cap; } Nx2Table;
static Nx2Table *as_task_table, *as_chan_table;
static long long as_tasks_len, as_chans_len; /* atomic ids */
static pthread_mutex_t as_registry_lock =
    PTHREAD_MUTEX_INITIALIZER;
static Nx2Deque as_global;
static int as_global_lock; /* spinlock */
static Nx2Worker as_workers[AS_MAX_WORKERS];
static int as_workers_config = 1, as_workers_explicit;
static int as_running, as_stop_code, as_idle_count;
static int as_poller_active, as_fd_waiters;
static long long as_run_stop_task, as_run_deadline_ms;
static long long as_run_stop_task_a = -1;
static long long as_runtime_serial;
static int as_epoll_fd = -1;
static long long as_ready_total, as_live_a;
/* In-flight tokens: picked/waking tasks hold one until
   bookkeeping/enqueue; deadlock must not fire meanwhile. */
static long long as_inflight_a;
static long long as_next_deadline_a;
/* Bumped per deadline publish; expire rescans on change
   instead of orphaning a timeout (item 28C). */
static long long as_deadline_gen_a;
static long long as_switches_a, as_steals_a;
static long long as_direct_handoffs_a;
/* Parked-stack copying (0.122): copy-outs total, tasks
   currently copied out, heap bytes they hold. */
static long long as_stack_copyouts_a;
static long long as_stack_copied_now_a;
static long long as_stack_copy_bytes_a;
static int as_stack_copy_on = 1, as_stack_copy_explicit;
static long long as_stolen_a, as_preemptions_a;
static int as_running_a, as_preempt_on;
static int as_stop_code_a;
static long long as_run_deadline_a;
static long long as_quantum_ms = 10;
/* Timer thread publishes its clock every 1 ms; dispatch
   uses the cache instead of clock_gettime per task. */
static long long as_now_ns_cached_a;
static int as_preempt_explicit, as_env_read;
static _Thread_local Nx2Worker *as_tls_worker;
static _Thread_local long long as_tls_current = -1;
static _Thread_local Nx2Task *as_tls_task;
static _Thread_local long long as_tls_pipe_write = -1;
static _Thread_local long long *as_tls_select;
static _Thread_local size_t as_tls_select_len;
static _Thread_local size_t as_tls_select_cap;
static _Thread_local char as_tls_task_name[64];
static _Thread_local long long nx2_ctx_tls;
static void as_task_entry(void);
int nx2_async_yield(void);

static long long as_now_ns(void) {
    struct timespec ts;
    clock_gettime(CLOCK_MONOTONIC, &ts);
    return (long long)ts.tv_sec * 1000000000LL + ts.tv_nsec;
}
static long long as_now_ms_cached(void) {
    long long ns = atomic_load(&as_now_ns_cached_a);
    return ns ? ns / 1000000LL : now_ms();
}
static void as_ctx_switch(Nx2Ctx *from, Nx2Ctx *to,
                          void **target_fiber) {
    as_tsan_fiber_switch(target_fiber);
#ifdef AS_ASM_SWITCH
    nx2_async_switch_asm(&from->rsp, to->rsp);
#else
    swapcontext(from, to);
#endif
}
static int as_ctx_init(Nx2Ctx *ctx, void *stack_base,
                       size_t stack_bytes, long page) {
#ifdef AS_ASM_SWITCH
    uintptr_t top = (uintptr_t)stack_base + (uintptr_t)page +
                    stack_bytes;
    top &= ~(uintptr_t)15;
    uintptr_t *frame = (uintptr_t *)(top - 8 * 8);
    for (int i = 0; i < 6; i++) frame[i] = 0;
    frame[6] = (uintptr_t)as_task_entry;
    frame[7] = 0;
    ctx->rsp = frame;
    return 0;
#else
    if (getcontext(ctx)) return -1;
    ctx->uc_stack.ss_sp = (char *)stack_base + page;
    ctx->uc_stack.ss_size = stack_bytes;
    ctx->uc_link = NULL;
    makecontext(ctx, as_task_entry, 0);
    return 0;
#endif
}
static int as_grow(void **items, size_t *cap, size_t need,
                   size_t size) {
    if (need <= *cap) return 0;
    size_t next = *cap ? *cap : 64;
    while (next < need) next *= 2;
    void *grown = realloc(*items, next * size);
    if (!grown) return -1;
    *items = grown; *cap = next;
    return 0;
}
/* Small-array grow (joiner/select lists): start at 4, not
   64, so a parked selector retains no 512-byte array. */
static int as_grow_int(void **items, int *cap, int need,
                       size_t size) {
    if (need <= *cap) return 0;
    int next = *cap ? *cap : 4;
    while (next < need) next *= 2;
    void *grown = realloc(*items, (size_t)next * size);
    if (!grown) return -1;
    *items = grown; *cap = next;
    return 0;
}
/* Registry lookup: lock-free; unpublished id reads NULL. */
static void *as_table_get(Nx2Table **tablep, long long id) {
    if (id < 0) return NULL;
    Nx2Table *table = atomic_load(tablep);
    if (!table || (size_t)id >= table->cap) return NULL;
    void *ptr = atomic_load(&table->slots[id]);
    if (ptr) as_tsan_acquire(&table->slots[id]);
    return ptr;
}
static Nx2Task *as_task(long long id) {
    return (Nx2Task *)as_table_get(&as_task_table, id);
}
static Nx2Chan *as_chan(long long id) {
    Nx2Chan *chan = (Nx2Chan *)as_table_get(&as_chan_table, id);
    if (!chan || !atomic_load(&chan->used)) return NULL;
    return chan;
}
/* Reserve an id and publish ptr. */
static long long as_table_publish(Nx2Table **tablep,
                                  long long *next_id,
                                  void *ptr) {
    long long id = atomic_fetch_add(next_id, 1);
    Nx2Table *table = atomic_load(tablep);
    if (!table || (size_t)id >= table->cap) {
        pthread_mutex_lock(&as_registry_lock);
        table = atomic_load(tablep);
        if (!table || (size_t)id >= table->cap) {
            size_t cap = table ? table->cap : 1024;
            while ((size_t)id >= cap) cap *= 2;
            Nx2Table *grown = malloc(sizeof(Nx2Table));
            void **slots = calloc(cap, sizeof(void *));
            if (!grown || !slots) {
                free(grown); free(slots);
                pthread_mutex_unlock(&as_registry_lock);
                return -1;
            }
            if (table)
                for (size_t i = 0; i < table->cap; i++)
                    slots[i] = atomic_load(&table->slots[i]);
            grown->slots = slots;
            grown->cap = cap;
            atomic_store(tablep, grown);
            table = grown;
        }
        pthread_mutex_unlock(&as_registry_lock);
    }
    as_tsan_release(&table->slots[id]);
    atomic_store(&table->slots[id], ptr);
    return id;
}
/* Ring deque ops (queue lock held). */
static int as_deque_push(Nx2Deque *q, long long id) {
    if (q->len == q->cap) {
        size_t cap = q->cap ? q->cap * 2 : 64;
        long long *items = malloc(cap * sizeof(long long));
        if (!items) return -1;
        for (size_t i = 0; i < q->len; i++)
            items[i] = q->items[(q->head + i) & (q->cap - 1)];
        free(q->items);
        q->items = items;
        q->cap = cap;
        q->head = 0;
    }
    q->items[(q->head + q->len) & (q->cap - 1)] = id;
    atomic_store(&q->len, q->len + 1);
    return 0;
}
static long long as_deque_pop_front(Nx2Deque *q) {
    if (!q->len) return -1;
    long long id = q->items[q->head];
    q->head = (q->head + 1) & (q->cap - 1);
    atomic_store(&q->len, q->len - 1);
    if (!q->len) q->head = 0;
    return id;
}
static int *as_queue_lock(Nx2Worker *worker) {
    return worker ? &worker->queue_lock : &as_global_lock;
}
/* Wake one idle worker; as_wake_idle takes as_lock only
   to signal, pairing with the ready recheck. */
static void as_broadcast_locked(void) {
    if (as_cond_ready && atomic_load(&as_idle_count) > 0)
        pthread_cond_signal(&as_cond);
}
static void as_broadcast_all_locked(void) {
    if (as_cond_ready && atomic_load(&as_idle_count) > 0)
        pthread_cond_broadcast(&as_cond);
}
static void as_wake_idle(void) {
    if (atomic_load(&as_idle_count) <= 0) return;
    pthread_mutex_lock(&as_lock);
    as_broadcast_locked();
    pthread_mutex_unlock(&as_lock);
}
static void as_enqueue(long long id, int have_lock);
static void as_enqueue_signal(int have_lock, int need) {
    if (!need) return;
    if (have_lock) as_broadcast_locked();
    else as_wake_idle();
}
/* Enqueue without signalling; caller signals after
   releasing any channel lock (lock-order inversion). */
static void as_enqueue_deferred(long long id,
                                int *need_signal) {
    Nx2Task *task = as_task(id);
    if (task) atomic_store(&task->queued, 1);
    Nx2Worker *worker = as_tls_worker;
    Nx2Deque *q = worker ? &worker->local : &as_global;
    int *lock = as_queue_lock(worker);
    as_spin_lock(lock);
    int failed = as_deque_push(q, id);
    size_t len = q->len;
    as_spin_unlock(lock);
    if (failed && worker) {
        as_spin_lock(&as_global_lock);
        as_deque_push(&as_global, id);
        as_spin_unlock(&as_global_lock);
        worker = NULL;
        len = 2;
    }
    atomic_fetch_add(&as_ready_total, 1);
    *need_signal = (!worker || len > 1);
}
static void as_enqueue(long long id, int have_lock) {
    Nx2Task *task = as_task(id);
    if (task) atomic_store(&task->queued, 1);
    Nx2Worker *worker = as_tls_worker;
    Nx2Deque *q = worker ? &worker->local : &as_global;
    int *lock = as_queue_lock(worker);
    as_spin_lock(lock);
    int failed = as_deque_push(q, id);
    size_t len = q->len;
    as_spin_unlock(lock);
    if (failed && worker) {
        as_spin_lock(&as_global_lock);
        as_deque_push(&as_global, id);
        as_spin_unlock(&as_global_lock);
        worker = NULL;
        len = 2;
    }
    atomic_fetch_add(&as_ready_total, 1);
    /* No idle wake for a sole local wake (ping-pong
       partner runs next on this worker). */
    if (!worker || len > 1) {
        if (have_lock) as_broadcast_locked();
        else as_wake_idle();
    }
}
/* Per-task join spinlock (registration vs completion). */
static void as_join_lock(Nx2Task *task) {
    as_spin_lock(&task->join_spin);
}
static void as_join_unlock(Nx2Task *task) {
    as_spin_unlock(&task->join_spin);
}
/* TSan-only sync with a wake claimer (join lock orders
   the annotations; no-op without TSan). */
static void as_tsan_sync_join(Nx2Task *task) {
#if defined(__GNUC__) || defined(__clang__)
    if (__tsan_acquire) {
        as_join_lock(task);
        as_join_unlock(task);
        as_tsan_acquire(task);
    }
#else
    (void)task;
#endif
}
/* Wake claim: join lock serializes vs bookkeeping. */
static void as_wake_inner(long long id, int code,
                          int *need_signal) {
    Nx2Task *task = as_task(id);
    *need_signal = 0;
    if (!task) return;
    int enqueue = 0;
    as_join_lock(task);
    if (atomic_load(&task->state) == AS_PARKED &&
        atomic_load(&task->switch_state) != 2) {
        /* Claim the pending slot if the parker has not
           switched out yet; switch_state 2 (checked above)
           means an earlier wake already claimed this park,
           so a later cancel/timeout must not overwrite it. */
        atomic_store(&task->park_result, code);
        as_tsan_release(task); /* payload HB, see sync_join */
        int expect = 1;
        if (!atomic_cas(&task->switch_state, &expect, 2) &&
            expect != 2) {
            /* Claim PARKED->READY exactly once vs the
               receiving scheduler's pending-wake path. */
            int state = AS_PARKED;
            if (atomic_cas(&task->state, &state, AS_READY)) {
                atomic_store(&task->park_reason, AP_NONE);
                atomic_store(&task->deadline_ms, -1);
                atomic_store(&task->queued, 1);
                enqueue = 1;
            }
        }
    }
    as_join_unlock(task);
    if (enqueue) as_enqueue_deferred(id, need_signal);
}
/* Wake claim without as_lock; caller signals idle. */
static void as_wake_deferred(long long id, int code,
                             int *need_signal) {
    int token = as_tls_current < 0;
    if (token) atomic_fetch_add(&as_inflight_a, 1);
    as_wake_inner(id, code, need_signal);
    if (token) atomic_fetch_add(&as_inflight_a, -1);
}
static void as_wake_locked(long long id, int code) {
    /* A running waker already holds a pick token; only
       external wakes need their own in-flight token. */
    int need_signal = 0;
    as_wake_deferred(id, code, &need_signal);
    as_enqueue_signal(1, need_signal);
}
/* Switch-out bookkeeping for a direct switcher, run by
   the receiving side (idempotent via direct_from). */
static void as_direct_bookkeeping(Nx2Worker *worker) {
    if (!worker) return;
    long long id = worker->direct_from;
    if (id < 0) return;
    worker->direct_from = -1;
    Nx2Task *task = as_task(id);
    if (!task) return;
    if (atomic_load(&task->state) == AS_DONE) {
        /* Finishing task direct-switched to its joiner:
           the receiving side pools its stack and frees its
           joiner/select arrays (it never resumes). */
        as_free_stack(task);
        return;
    }
    /* switch_state/state CAS arbitrate vs racing wakes. */
    int sw = atomic_load(&task->switch_state);
    if (sw == 2) as_tsan_sync_join(task);
    if (sw != 2) {
        int expect = 1;
        if (atomic_cas(&task->switch_state, &expect, 0)) {
            /* Parked, switched out, no wake claimed yet:
               the one point where its stack may be copied
               out (join lock inside arbitrates vs wakes). */
            as_stack_maybe_copy_out(task);
            return;
        }
        if (expect != 2) return;
    }
    int state = AS_PARKED;
    int enqueue = atomic_cas(&task->state, &state, AS_READY);
    if (enqueue) {
        atomic_store(&task->park_reason, AP_NONE);
        atomic_store(&task->deadline_ms, -1);
        atomic_store(&task->queued, 1);
    }
    sw = 2;
    atomic_cas(&task->switch_state, &sw, 0);
    if (enqueue) as_enqueue(id, 0);
}
/* Wait queues: channel lock only; live_entries mirrors
   len-head atomically. Compaction bounds the array. */
static int as_wait_push_track(Nx2WaitQueue *queue,
                              long long task, long long seq,
                              int track_live) {
    if (queue->head == queue->len) {
        queue->head = 0;
        queue->len = 0;
    } else if (queue->head >= 1024 &&
               queue->head > queue->len - queue->head) {
        memmove(queue->items, queue->items + queue->head,
                (queue->len - queue->head) *
                    sizeof(Nx2Waiter));
        queue->len -= queue->head;
        queue->head = 0;
    }
    if (as_grow((void **)&queue->items, &queue->cap,
                queue->len + 1, sizeof(Nx2Waiter)))
        return -1;
    queue->items[queue->len].task = task;
    queue->items[queue->len].seq = seq;
    queue->len++;
    if (track_live)
        atomic_fetch_add(&queue->live_entries, 1);
    return 0;
}
static int as_wait_push(Nx2WaitQueue *queue, long long task,
                        long long seq) {
    return as_wait_push_track(queue, task, seq, 1);
}
static long long as_wait_pop_track(Nx2WaitQueue *queue,
                                   long long chan, int reason,
                                   int track_live) {
    while (queue->head < queue->len) {
        Nx2Waiter waiter = queue->items[queue->head++];
        if (track_live)
            atomic_fetch_add(&queue->live_entries, -1);
        Nx2Task *task = as_task(waiter.task);
        if (task && atomic_load(&task->state) == AS_PARKED &&
            atomic_load(&task->park_seq) == waiter.seq &&
            atomic_load(&task->park_reason) == reason &&
            /* Selectors park with park_chan -1 (many
               channels); seq+reason validate the entry. */
            (chan < 0 || task->park_chan == chan ||
             reason == AP_SELECT))
            return waiter.task;
    }
    queue->head = 0;
    queue->len = 0;
    return -1;
}
static long long as_wait_pop(Nx2WaitQueue *queue, long long chan,
                             int reason) {
    return as_wait_pop_track(queue, chan, reason, 1);
}
/* Buffered wake hints, caller holds the channel lock and
   signals idle workers after releasing it. Only queues
   with live entries are popped (one atomic load each on
   the no-waiter path). *need_signal must start at 0. */
static void as_wake_chan_deferred(Nx2Chan *chan,
                                  long long chan_id,
                                  int *need_signal) {
    long long live_before =
        atomic_load(&chan->receivers.live_entries) +
        atomic_load(&chan->selectors.live_entries) +
        atomic_load(&chan->senders.live_entries);
    long long id;
    if (chan->count > 0 || chan->closed) {
        if (atomic_load(&chan->receivers.live_entries) > 0 &&
            (id = as_wait_pop(&chan->receivers, chan_id,
                              AP_CHAN_RECV)) >= 0)
            as_wake_deferred(id, 0, need_signal);
        if (atomic_load(&chan->selectors.live_entries) > 0 &&
            (id = as_wait_pop(&chan->selectors, chan_id,
                              AP_SELECT)) >= 0) {
            int signal = 0;
            as_wake_deferred(id, 0, &signal);
            *need_signal |= signal;
        }
    }
    if (chan->capacity == 0 || chan->count < chan->capacity ||
        chan->closed) {
        if (atomic_load(&chan->senders.live_entries) > 0 &&
            (id = as_wait_pop(&chan->senders, chan_id,
                              AP_CHAN_SEND)) >= 0) {
            int signal = 0;
            as_wake_deferred(id, 0, &signal);
            *need_signal |= signal;
        }
    }
    chan->waiters -= (int)(live_before -
        atomic_load(&chan->receivers.live_entries) -
        atomic_load(&chan->selectors.live_entries) -
        atomic_load(&chan->senders.live_entries));
    if (chan->waiters < 0) chan->waiters = 0;
}
static void as_wake_all_chan_deferred(Nx2Chan *chan,
                                      long long chan_id,
                                      int *need_signal) {
    /* Rendezvous queues do not maintain live_entries. */
    int track = chan->capacity > 0;
    long long id;
    while ((id = as_wait_pop_track(&chan->receivers, chan_id,
                             AP_CHAN_RECV, track)) >= 0) {
        int signal = 0;
        as_wake_deferred(id, 0, &signal);
        *need_signal |= signal;
    }
    while ((id = as_wait_pop_track(&chan->selectors, chan_id,
                             AP_SELECT, track)) >= 0) {
        int signal = 0;
        as_wake_deferred(id, 0, &signal);
        *need_signal |= signal;
    }
    while ((id = as_wait_pop_track(&chan->senders, chan_id,
                             AP_CHAN_SEND, track)) >= 0) {
        int signal = 0;
        as_wake_deferred(id, 0, &signal);
        *need_signal |= signal;
    }
}
/* ---- preemption: generated-code ranges from own ELF ---- */
typedef struct { uintptr_t lo, hi; } Nx2Range;
static Nx2Range *as_ranges;
static size_t as_ranges_len;
static int as_ranges_state; /* 0 unknown, 1 ready, -1 absent */
static int as_handler_state; /* 0 unknown, 1 ours, -1 busy */
static int as_range_cmp(const void *a, const void *b) {
    uintptr_t x = ((const Nx2Range *)a)->lo;
    uintptr_t y = ((const Nx2Range *)b)->lo;
    return x < y ? -1 : x > y;
}
static int as_load_ranges(void) {
    if (as_ranges_state) return as_ranges_state;
    as_ranges_state = -1;
#if defined(__x86_64__) || defined(__aarch64__)
    FILE *file = fopen("/proc/self/exe", "rb");
    if (!file) return -1;
    unsigned char eh[64];
    if (fread(eh, 1, sizeof eh, file) != sizeof eh ||
        eh[0] != 0x7f || eh[1] != 'E' || eh[4] != 2) {
        fclose(file);
        return -1;
    }
    unsigned type;
    memcpy(&type, eh + 16, 2);
    unsigned long long shoff, phoff;
    unsigned shentsize, shnum, phentsize, phnum;
    memcpy(&phoff, eh + 32, 8);
    memcpy(&shoff, eh + 40, 8);
    memcpy(&phentsize, eh + 54, 2);
    memcpy(&phnum, eh + 56, 2);
    memcpy(&shentsize, eh + 58, 2);
    memcpy(&shnum, eh + 60, 2);
    /* Load bias for ET_DYN via __executable_start. */
    extern char __executable_start;
    uintptr_t bias = 0;
    if (type == 3) { /* ET_DYN */
        uintptr_t lowest = ~(uintptr_t)0;
        for (unsigned i = 0; i < phnum; i++) {
            unsigned char ph[56];
            if (fseek(file, (long)(phoff + i * phentsize),
                      SEEK_SET) ||
                fread(ph, 1, sizeof ph, file) != sizeof ph)
                continue;
            unsigned ptype;
            unsigned long long vaddr;
            memcpy(&ptype, ph, 4);
            memcpy(&vaddr, ph + 16, 8);
            if (ptype == 1 && (uintptr_t)vaddr < lowest)
                lowest = (uintptr_t)vaddr & ~(uintptr_t)0xfff;
        }
        if (lowest != ~(uintptr_t)0)
            bias = (uintptr_t)&__executable_start - lowest;
    }
    /* Preferred: the .nixgen output section (see the
       preemption note at the top of this file). Section
       headers and shstrtab survive -s, and the range covers
       generated code inlined into main or clones renamed by
       the optimiser, which a symbol-name scan cannot see.
       Extended section numbering (shnum 0 / shstrndx
       SHN_XINDEX) is resolved through section header 0. */
    {
        unsigned shstrndx;
        memcpy(&shstrndx, eh + 62, 2);
        unsigned long long shnum_real = shnum;
        unsigned long long shstr_real = shstrndx;
        if (shoff && shentsize >= 64 &&
                (!shnum || shstrndx == 0xffff)) {
            unsigned char sh0[64];
            if (!fseek(file, (long)shoff, SEEK_SET) &&
                    fread(sh0, 1, sizeof sh0, file) ==
                        sizeof sh0) {
                if (!shnum) memcpy(&shnum_real, sh0 + 32, 8);
                if (shstrndx == 0xffff) {
                    unsigned link;
                    memcpy(&link, sh0 + 40, 4);
                    shstr_real = link;
                }
            }
        }
        if (shoff && shentsize >= 64 && shnum_real &&
                shnum_real <= 1048576 &&
                shstr_real < shnum_real) {
            unsigned char sh[64];
            unsigned long long names_off = 0, names_size = 0;
            if (!fseek(file, (long)(shoff +
                        shstr_real * shentsize), SEEK_SET) &&
                    fread(sh, 1, sizeof sh, file) ==
                        sizeof sh) {
                memcpy(&names_off, sh + 24, 8);
                memcpy(&names_size, sh + 32, 8);
            }
            char *names = NULL;
            if (names_size && names_size <= 67108864)
                names = malloc((size_t)names_size);
            if (names &&
                    !fseek(file, (long)names_off, SEEK_SET) &&
                    fread(names, 1, (size_t)names_size, file) ==
                        names_size) {
                for (unsigned long long i = 0;
                        i < shnum_real; i++) {
                    unsigned char sec[64];
                    if (fseek(file, (long)(shoff +
                                i * shentsize), SEEK_SET) ||
                            fread(sec, 1, sizeof sec, file) !=
                                sizeof sec)
                        continue;
                    unsigned name_off, shtype;
                    unsigned long long shflags, shaddr, shsize;
                    memcpy(&name_off, sec, 4);
                    memcpy(&shtype, sec + 4, 4);
                    memcpy(&shflags, sec + 8, 8);
                    memcpy(&shaddr, sec + 16, 8);
                    memcpy(&shsize, sec + 32, 8);
                    /* PROGBITS + EXECINSTR, non-empty. The
                       8-byte compare includes the NUL, so
                       only the exact .nixgen name matches,
                       and it stays inside the string table. */
                    if (shtype != 1 || !(shflags & 4) ||
                            !shaddr || !shsize ||
                            (unsigned long long)name_off + 8 >
                                names_size ||
                            memcmp(names + name_off,
                                ".nixgen", 8))
                        continue;
                    Nx2Range *range = malloc(sizeof *range);
                    if (!range) break;
                    range[0].lo = bias + (uintptr_t)shaddr;
                    range[0].hi = range[0].lo +
                        (uintptr_t)shsize;
                    as_ranges = range;
                    as_ranges_len = 1;
                    as_ranges_state = 1;
                    free(names);
                    fclose(file);
                    return 1;
                }
            }
            free(names);
        }
    }
    /* Fallback: .symtab (type 2) mini_* symbols, for
       binaries linked without the .nixgen script. */
    unsigned long long sym_off = 0, sym_size = 0;
    unsigned long long str_off = 0, str_size = 0;
    for (unsigned i = 0; i < shnum; i++) {
        unsigned char sh[64];
        if (fseek(file, (long)(shoff + i * shentsize),
                  SEEK_SET) ||
            fread(sh, 1, sizeof sh, file) != sizeof sh)
            continue;
        unsigned shtype, link;
        unsigned long long off, size;
        memcpy(&shtype, sh + 4, 4);
        memcpy(&off, sh + 24, 8);
        memcpy(&size, sh + 32, 8);
        memcpy(&link, sh + 40, 4);
        if (shtype != 2) continue;
        sym_off = off;
        sym_size = size;
        unsigned char lsh[64];
        if (!fseek(file, (long)(shoff + link * shentsize),
                   SEEK_SET) &&
            fread(lsh, 1, sizeof lsh, file) == sizeof lsh) {
            memcpy(&str_off, lsh + 24, 8);
            memcpy(&str_size, lsh + 32, 8);
        }
        break;
    }
    if (!sym_off || !str_off) { fclose(file); return -1; }
    char *strtab = malloc(str_size ? str_size : 1);
    Nx2Range *ranges = NULL;
    size_t len = 0, cap = 0;
    if (!strtab || fseek(file, (long)str_off, SEEK_SET) ||
        fread(strtab, 1, str_size, file) != str_size) {
        free(strtab);
        fclose(file);
        return -1;
    }
    for (unsigned long long at = 0; at + 24 <= sym_size;
         at += 24) {
        unsigned char sym[24];
        if (fseek(file, (long)(sym_off + at), SEEK_SET) ||
            fread(sym, 1, sizeof sym, file) != sizeof sym)
            break;
        unsigned name_off;
        unsigned char info;
        unsigned long long value, size;
        memcpy(&name_off, sym, 4);
        info = sym[4];
        memcpy(&value, sym + 8, 8);
        memcpy(&size, sym + 16, 8);
        if ((info & 0xf) != 2 || !value || !size ||
            (unsigned long long)name_off + 5 > str_size)
            continue;
        if (strncmp(strtab + name_off, "mini_", 5)) continue;
        if (as_grow((void **)&ranges, &cap, len + 1,
                    sizeof(Nx2Range)))
            break;
        ranges[len].lo = bias + (uintptr_t)value;
        ranges[len].hi = ranges[len].lo + (uintptr_t)size;
        len++;
    }
    free(strtab);
    fclose(file);
    if (!len) { free(ranges); return -1; }
    qsort(ranges, len, sizeof(Nx2Range), as_range_cmp);
    size_t merged = 0;
    for (size_t i = 0; i < len; i++) {
        if (merged && ranges[i].lo <= ranges[merged - 1].hi) {
            if (ranges[i].hi > ranges[merged - 1].hi)
                ranges[merged - 1].hi = ranges[i].hi;
        } else {
            ranges[merged++] = ranges[i];
        }
    }
    as_ranges = ranges;
    as_ranges_len = merged;
    as_ranges_state = 1;
    return 1;
#else
    return -1;
#endif
}
static int as_pc_generated(uintptr_t pc) {
    size_t lo = 0, hi = as_ranges_len;
    while (lo < hi) {
        size_t mid = (lo + hi) / 2;
        if (pc < as_ranges[mid].lo) hi = mid;
        else if (pc >= as_ranges[mid].hi) lo = mid + 1;
        else return 1;
    }
    return 0;
}
#ifdef AS_PREEMPT_AVAILABLE
static void as_preempt_handler(int sig, siginfo_t *info,
                               void *ucv) {
    (void)sig;
    (void)info;
    Nx2Worker *worker = as_tls_worker;
    long long id = as_tls_current;
    if (!worker || id < 0 || !as_tls_task) return;
    if (as_tls_task->lock_pins > 0) return;
    if (!atomic_load(&as_preempt_on)) return;
    if (as_now_ns() <
        atomic_load(&worker->quantum_deadline_ns))
        return;
    long long ready = atomic_load(&as_ready_total);
    long long deadline = atomic_load(&as_next_deadline_a);
    long long run_deadline =
        atomic_load(&as_run_deadline_a);
    long long now = now_ms();
    if (ready <= 0 &&
        (deadline < 0 || deadline > now) &&
        !atomic_load(&as_stop_code_a) &&
        (run_deadline < 0 || run_deadline > now))
        return; /* nothing else could run */
    ucontext_t *uc = (ucontext_t *)ucv;
#if defined(__x86_64__)
    uintptr_t pc = (uintptr_t)uc->uc_mcontext.gregs[REG_RIP];
#elif defined(__aarch64__)
    uintptr_t pc = (uintptr_t)uc->uc_mcontext.pc;
#else
    uintptr_t pc = 0;
#endif
    if (!as_pc_generated(pc)) {
        /* Seam/libc/FFI: do not switch here. Mark pending;
           the next spawn safepoint yields, so a spawn loop
           (mostly seam time) still rotates fairly. */
        atomic_store(&worker->preempt_pending, 1);
        return;
    }
    int saved_errno = errno;
    atomic_store(&worker->preempted_id, id);
    /* Unblock SIGURG before switching out: the mask is
       per-thread, not per-context, and the scheduler does
       no per-switch mask syscalls (they dominated spawn/
       channel costs). Scheduler/seam code is safe to
       interrupt because the PC check above refuses to
       switch there and only marks preempt_pending. */
    sigset_t set;
    sigemptyset(&set);
    sigaddset(&set, SIGURG);
    sigprocmask(SIG_UNBLOCK, &set, NULL);
    atomic_fetch_add(&as_switches_a, 1);
    as_ctx_switch(&as_tls_task->ctx, &worker->sched_ctx,
                  &worker->tsan_fiber);
    errno = saved_errno;
}
#endif /* AS_PREEMPT_AVAILABLE */
static int as_install_handler(void) {
#ifndef AS_PREEMPT_AVAILABLE
    return -1;
#else
    if (as_handler_state) return as_handler_state;
    struct sigaction current;
    memset(&current, 0, sizeof current);
    if (sigaction(SIGURG, NULL, &current)) {
        as_handler_state = -1;
        return -1;
    }
    if (current.sa_handler != SIG_DFL &&
        current.sa_handler != SIG_IGN) {
        as_handler_state = -1; /* user owns SIGURG */
        return -1;
    }
    struct sigaction action;
    memset(&action, 0, sizeof action);
    action.sa_sigaction = as_preempt_handler;
    action.sa_flags = SA_SIGINFO;
    sigemptyset(&action.sa_mask);
    if (sigaction(SIGURG, &action, NULL)) {
        as_handler_state = -1;
        return -1;
    }
    as_handler_state = 1;
    return 1;
#endif
}
static void *as_timer_main(void *unused) {
    (void)unused;
    sigset_t set;
    sigemptyset(&set);
    sigaddset(&set, SIGURG);
    pthread_sigmask(SIG_BLOCK, &set, NULL);
    for (;;) {
        struct timespec ts = {0, 1000000L};
        nanosleep(&ts, NULL);
        long long now = as_now_ns();
        atomic_store(&as_now_ns_cached_a, now);
        if (!atomic_load(&as_running_a) ||
            !atomic_load(&as_preempt_on))
            continue;
        for (int i = 0; i < AS_MAX_WORKERS; i++) {
            Nx2Worker *worker = &as_workers[i];
            if (!atomic_load(&worker->active)) continue;
            if (atomic_load(&worker->current) < 0) continue;
            if (now < atomic_load(
                          &worker->quantum_deadline_ns))
                continue;
#ifdef AS_PREEMPT_AVAILABLE
            pthread_kill(worker->thread, SIGURG);
#endif
        }
    }
    return NULL;
}
static void as_ensure_timer(void) {
    static int started;
    if (started) return;
    started = 1;
    pthread_t thread;
    if (!pthread_create(&thread, NULL, as_timer_main, NULL))
        pthread_detach(thread);
}
static void as_read_env_locked(void) {
    if (as_env_read) return;
    as_env_read = 1;
    if (!as_workers_explicit) {
        const char *env = getenv("NX_ASYNC_WORKERS");
        if (env) {
            long n = strtol(env, NULL, 10);
            if (n >= 1 && n <= AS_MAX_WORKERS)
                as_workers_config = (int)n;
        }
    }
    if (!as_preempt_explicit) {
        const char *env = getenv("NX_ASYNC_PREEMPT");
        atomic_store(&as_preempt_on,
                     !(env && env[0] == '0'));
    }
    if (!as_stack_copy_explicit) {
        const char *env = getenv("NX_ASYNC_STACK_COPY");
        atomic_store(&as_stack_copy_on,
                     !(env && env[0] == '0'));
    }
}
static void as_sigurg_mask(int block) {
#ifndef AS_PREEMPT_AVAILABLE
    (void)block;
#else
    sigset_t set;
    sigemptyset(&set);
    sigaddset(&set, SIGURG);
    pthread_sigmask(block ? SIG_BLOCK : SIG_UNBLOCK,
                    &set, NULL);
#endif
}

/* Lower next-deadline hint; callers publish AFTER the
   AS_PARKED store (see generation note above). */
static void as_publish_deadline(long long deadline) {
    if (deadline < 0) return;
    atomic_fetch_add(&as_deadline_gen_a, 1);
    long long cur = atomic_load(&as_next_deadline_a);
    while (cur < 0 || deadline < cur) {
        if (atomic_cas(&as_next_deadline_a, &cur, deadline))
            return;
    }
}
static int as_park_locked_seq(long long seq, int preset);
static int as_park_locked(void);
#endif /* __linux__ (reopened in posix_async_core2.inc) */
