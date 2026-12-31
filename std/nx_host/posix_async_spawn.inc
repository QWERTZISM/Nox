/* SPDX-License-Identifier: MIT */
/* nx_host.c fragment (0.119 split): posix_async_spawn.
   Stack pooling, task-record arenas, spawn, direct
   handoff park/completion switches and the as_lock park
   used by sleep/fd. Included after posix_async_core.inc,
   before the scheduler. */
#if defined(__linux__)
/* Finished stacks: per-worker cache (owner only) in front
   of a global pool under its own lock, plus a 256-stack
   mmap arena for cold spawns. Guard pages are mprotected
   once, on first carve/mmap; pooled stacks keep theirs. */
typedef struct Nx2StackEntry Nx2StackPoolEntry;
static int as_stack_lock; /* spinlock */
static char *as_arena_next;
static size_t as_arena_left;
static long long as_arena_stack_bytes;
static size_t as_arena_slot;
static Nx2StackPoolEntry *as_stack_pool;
static size_t as_stack_pool_len, as_stack_pool_cap;
/* Caller holds as_stack_lock. fresh=1 needs mprotect. */
static void *as_stack_pool_take_locked(long long stack_bytes,
                                       size_t *map_bytes,
                                       int *from_arena,
                                       int *fresh) {
    *fresh = 0;
    for (size_t i = as_stack_pool_len; i-- > 0;) {
        if (as_stack_pool[i].stack_bytes == stack_bytes) {
            void *base = as_stack_pool[i].base;
            *map_bytes = as_stack_pool[i].map_bytes;
            *from_arena = as_stack_pool[i].from_arena;
            as_stack_pool[i] =
                as_stack_pool[--as_stack_pool_len];
            return base;
        }
    }
    size_t slot = as_arena_slot;
    if (as_arena_stack_bytes == stack_bytes &&
        as_arena_left >= slot) {
        void *base = as_arena_next;
        as_arena_next += slot;
        as_arena_left -= slot;
        *map_bytes = slot;
        *from_arena = 1;
        *fresh = 1;
        return base;
    }
    return NULL;
}
/* Return a cold pooled stack's resident pages to the OS
   (virtual slot kept for reuse; first touch faults the
   top page back in). Only stacks beyond the resident pool
   allowance are trimmed, so hot spawn/finish recycling
   through the worker cache never pays the syscall. */
static void as_stack_trim(void *base, size_t map_bytes) {
    long page = sysconf(_SC_PAGESIZE);
    if (page <= 0) page = 4096;
    if (map_bytes > (size_t)page)
        madvise((char *)base + page, map_bytes - (size_t)page,
                MADV_DONTNEED);
}
#define AS_STACK_POOL_RESIDENT 256
static void as_stack_give(void *base, size_t map_bytes,
                          long long stack_bytes,
                          int from_arena) {
    Nx2Worker *worker = as_tls_worker;
    if (worker && worker->stack_cache_len >= 32) {
        /* Flush half the cache to the global pool under
           one lock acquisition. */
        as_spin_lock(&as_stack_lock);
        if (!as_grow((void **)&as_stack_pool,
                     &as_stack_pool_cap,
                     as_stack_pool_len + 16,
                     sizeof(Nx2StackPoolEntry))) {
            for (int i = 0; i < 16; i++) {
                if (as_stack_pool_len >=
                    AS_STACK_POOL_RESIDENT)
                    as_stack_trim(
                        worker->stack_cache[i].base,
                        worker->stack_cache[i].map_bytes);
                as_stack_pool[as_stack_pool_len++] =
                    worker->stack_cache[i];
            }
            memmove(&worker->stack_cache[0],
                    &worker->stack_cache[16],
                    16 * sizeof worker->stack_cache[0]);
            worker->stack_cache_len = 16;
        }
        as_spin_unlock(&as_stack_lock);
    }
    if (worker && worker->stack_cache_len < 32) {
        int at = worker->stack_cache_len++;
        worker->stack_cache[at].base = base;
        worker->stack_cache[at].map_bytes = map_bytes;
        worker->stack_cache[at].stack_bytes = stack_bytes;
        worker->stack_cache[at].from_arena = from_arena;
        return;
    }
    void *unmap_base = NULL;
    size_t unmap_bytes = 0;
    int trim = 0;
    as_spin_lock(&as_stack_lock);
    trim = as_stack_pool_len >= AS_STACK_POOL_RESIDENT;
    if (as_stack_pool_len >= 16384 ||
        as_grow((void **)&as_stack_pool, &as_stack_pool_cap,
                as_stack_pool_len + 1,
                sizeof(Nx2StackPoolEntry))) {
        if (!from_arena) {
            unmap_base = base;
            unmap_bytes = map_bytes;
        }
    } else {
        as_stack_pool[as_stack_pool_len].base = base;
        as_stack_pool[as_stack_pool_len].map_bytes = map_bytes;
        as_stack_pool[as_stack_pool_len].stack_bytes =
            stack_bytes;
        as_stack_pool[as_stack_pool_len].from_arena =
            from_arena;
        as_stack_pool_len++;
    }
    as_spin_unlock(&as_stack_lock);
    if (trim && !unmap_base) as_stack_trim(base, map_bytes);
    if (unmap_base) munmap(unmap_base, unmap_bytes);
}
static void *as_stack_take(long long stack_bytes, long page,
                           size_t *map_bytes, int *from_arena) {
    Nx2Worker *worker = as_tls_worker;
    if (worker) {
        for (int i = worker->stack_cache_len; i-- > 0;) {
            if (worker->stack_cache[i].stack_bytes ==
                stack_bytes) {
                void *base = worker->stack_cache[i].base;
                *map_bytes = worker->stack_cache[i].map_bytes;
                *from_arena =
                    worker->stack_cache[i].from_arena;
                worker->stack_cache[i] =
                    worker->stack_cache[
                        --worker->stack_cache_len];
                return base;
            }
        }
    }
    int fresh = 0;
    void *base = NULL;
    if (worker && worker->stack_cache_len <= 16) {
        /* Batch refill: up to 16 stacks under one lock. */
        Nx2StackPoolEntry batch[16];
        int batch_fresh[16];
        int got = 0;
        as_spin_lock(&as_stack_lock);
        while (got < 16) {
            size_t mb;
            int fa, fr;
            void *b = as_stack_pool_take_locked(
                stack_bytes, &mb, &fa, &fr);
            if (!b) break;
            batch[got].base = b;
            batch[got].map_bytes = mb;
            batch[got].stack_bytes = stack_bytes;
            batch[got].from_arena = fa;
            batch_fresh[got] = fr;
            got++;
        }
        as_spin_unlock(&as_stack_lock);
        if (got) {
            for (int i = 0; i < got; i++)
                if (batch_fresh[i])
                    mprotect(batch[i].base, (size_t)page,
                             PROT_NONE);
            base = batch[0].base;
            *map_bytes = batch[0].map_bytes;
            *from_arena = batch[0].from_arena;
            for (int i = 1; i < got; i++)
                worker->stack_cache[
                    worker->stack_cache_len++] = batch[i];
            return base;
        }
    }
    as_spin_lock(&as_stack_lock);
    base = as_stack_pool_take_locked(
        stack_bytes, map_bytes, from_arena, &fresh);
    as_spin_unlock(&as_stack_lock);
    if (!base) {
        /* Install a fresh arena chunk (256 stacks) and
           carve from it; fall back to a lone mmap. */
        size_t slot = (size_t)stack_bytes + (size_t)page;
        size_t chunk = slot * 256;
        char *arena = mmap(NULL, chunk,
                           PROT_READ | PROT_WRITE,
                           MAP_PRIVATE | MAP_ANONYMOUS |
                               MAP_NORESERVE,
                           -1, 0);
        if (arena != MAP_FAILED) {
            as_spin_lock(&as_stack_lock);
            if (as_arena_stack_bytes != stack_bytes ||
                as_arena_left < slot) {
                as_arena_next = arena;
                as_arena_left = chunk;
                as_arena_stack_bytes = stack_bytes;
                as_arena_slot = slot;
                base = as_stack_pool_take_locked(
                    stack_bytes, map_bytes, from_arena,
                    &fresh);
                as_spin_unlock(&as_stack_lock);
            } else {
                as_spin_unlock(&as_stack_lock);
                munmap(arena, chunk);
                as_spin_lock(&as_stack_lock);
                base = as_stack_pool_take_locked(
                    stack_bytes, map_bytes, from_arena,
                    &fresh);
                as_spin_unlock(&as_stack_lock);
            }
        }
        if (!base) {
            *map_bytes = slot;
            *from_arena = 0;
            fresh = 1;
            base = mmap(NULL, slot,
                        PROT_READ | PROT_WRITE,
                        MAP_PRIVATE | MAP_ANONYMOUS |
                            MAP_NORESERVE,
                        -1, 0);
            if (base == MAP_FAILED) return NULL;
        }
    }
    if (fresh && mprotect(base, (size_t)page, PROT_NONE)) {
        if (!*from_arena) munmap(base, *map_bytes);
        return NULL;
    }
    return base;
}
/* Task records: bump-allocated from per-worker arenas
   (global arena outside workers), never reused or freed:
   stale AsyncTask handles must keep observing their own
   done state and result after later spawns. Pooling the
   allocation removes a calloc per spawn, not the record. */
static pthread_mutex_t as_task_arena_lock =
    PTHREAD_MUTEX_INITIALIZER;
static void *as_task_arena_next, *as_task_arena_end;
static Nx2Task *as_task_record(void) {
    Nx2Worker *worker = as_tls_worker;
    void **next = worker ? &worker->arena_next
                         : &as_task_arena_next;
    void **end = worker ? &worker->arena_end
                        : &as_task_arena_end;
    if (!worker)
        pthread_mutex_lock(&as_task_arena_lock);
    if ((char *)*next + sizeof(Nx2Task) > (char *)*end) {
        /* mmap zero chunk: unused tail records stay
           non-resident (calloc would memset the chunk). */
        size_t bytes = 256 * sizeof(Nx2Task);
        Nx2Task *chunk = mmap(NULL, bytes,
                              PROT_READ | PROT_WRITE,
                              MAP_PRIVATE | MAP_ANONYMOUS |
                                  MAP_NORESERVE, -1, 0);
        if (chunk == MAP_FAILED)
            chunk = calloc(256, sizeof(Nx2Task));
        if (!chunk) {
            if (!worker)
                pthread_mutex_unlock(&as_task_arena_lock);
            return NULL;
        }
        *next = chunk;
        *end = chunk + 256;
    }
    Nx2Task *task = (Nx2Task *)*next;
    *next = (char *)*next + sizeof(Nx2Task);
    if (!worker)
        pthread_mutex_unlock(&as_task_arena_lock);
    return task;
}
static long as_page_size_cached(void) {
    static long as_page_size;
    long page = atomic_load(&as_page_size);
    if (page <= 0) {
        page = sysconf(_SC_PAGESIZE);
        if (page <= 0) page = 4096;
        atomic_store(&as_page_size, page);
    }
    return page;
}
/* ---- parked-stack copying (0.122) ----
   See posix_async_core.inc header for the contract. The
   live-task threshold keeps small programs and channel
   ping-pong on the plain resident stack: copy-out pays a
   malloc + memcpy + madvise and copy-in a memcpy + page
   fault, which only wins when parked-task RAM binds. */
#define AS_STACK_COPY_MIN_LIVE 8192
#define AS_STACK_COPY_MAX_USED 2048
static void as_stack_maybe_copy_out(Nx2Task *task) {
#ifndef AS_ASM_SWITCH
    (void)task;
#else
    if (!atomic_load(&as_stack_copy_on) ||
        atomic_load(&as_live_a) <= AS_STACK_COPY_MIN_LIVE ||
        !task->stack_base)
        return;
    int reason = atomic_load(&task->park_reason);
    if (reason == AP_NONE || reason == AP_CHAN_SEND)
        return;
    Nx2TaskCold *cold = atomic_load(&task->cold);
    if (cold && cold->stack_copy) return;
    long page = as_page_size_cached();
    uintptr_t top = (uintptr_t)task->stack_base +
                    (uintptr_t)page +
                    (uintptr_t)task->stack_bytes;
    uintptr_t rsp = (uintptr_t)task->ctx.rsp;
    if (rsp < (uintptr_t)task->stack_base + (uintptr_t)page ||
        rsp >= top)
        return;
    size_t used = (size_t)(top - rsp);
    if (used > AS_STACK_COPY_MAX_USED) return;
    long long seq = atomic_load(&task->park_seq);
    void *copy = malloc(used);
    if (!copy) return;
    /* Join lock arbitrates vs wake claims: a wake that
       already claimed (switch_state 2 / state READY) or a
       re-park (seq moved) aborts the copy; a later wake
       blocks here until the copy is published, then its
       dispatch copies back in before switching. */
    as_join_lock(task);
    cold = atomic_load(&task->cold);
    if (atomic_load(&task->state) != AS_PARKED ||
        atomic_load(&task->switch_state) != 0 ||
        atomic_load(&task->park_reason) != reason ||
        atomic_load(&task->park_seq) != seq ||
        (uintptr_t)task->ctx.rsp != rsp ||
        (cold && cold->stack_copy)) {
        as_join_unlock(task);
        free(copy);
        return;
    }
    cold = as_task_cold(task, 1);
    if (!cold) {
        as_join_unlock(task);
        free(copy);
        return;
    }
    as_tsan_acquire(task); /* parker released at switch-out */
    memcpy(copy, (void *)rsp, used);
    cold->stack_copy = copy;
    cold->stack_copy_len = (int)used;
    madvise((char *)task->stack_base + page,
            (size_t)task->stack_bytes, MADV_DONTNEED);
    atomic_fetch_add(&as_stack_copyouts_a, 1);
    atomic_fetch_add(&as_stack_copied_now_a, 1);
    atomic_fetch_add(&as_stack_copy_bytes_a, (long long)used);
    as_join_unlock(task);
#endif
}
/* Restore a copied-out stack before switching to its
   task (scheduler dispatch and direct switch). No-op for
   the common never-copied task: one atomic cold load. */
static void as_stack_copy_in(Nx2Task *task) {
    Nx2TaskCold *cold = atomic_load(&task->cold);
    if (!cold || !cold->stack_copy || !task->stack_base)
        return;
    long page = as_page_size_cached();
    uintptr_t top = (uintptr_t)task->stack_base +
                    (uintptr_t)page +
                    (uintptr_t)task->stack_bytes;
    memcpy((void *)(top - (uintptr_t)cold->stack_copy_len),
           cold->stack_copy, (size_t)cold->stack_copy_len);
    atomic_fetch_add(&as_stack_copied_now_a, -1);
    atomic_fetch_add(&as_stack_copy_bytes_a,
                     -(long long)cold->stack_copy_len);
    free(cold->stack_copy);
    cold->stack_copy = NULL;
    cold->stack_copy_len = 0;
    as_tsan_release(task); /* resumer acquires at park return */
}
/* First-dispatch stack allocation (lazy stack, above).
   Runs on the dispatching worker, so the stack comes from
   that worker's cache. 0 ok, -1 allocation failure. */
static int as_task_ensure_stack(Nx2Task *task) {
    if (task->stack_base) return 0;
    long page = as_page_size_cached();
    size_t map_bytes = (size_t)task->stack_bytes +
                       (size_t)page;
    int from_arena = 0;
    void *base = as_stack_take(task->stack_bytes, page,
                               &map_bytes, &from_arena);
    if (!base) return -1;
    if (as_ctx_init(&task->ctx, base,
                    (size_t)task->stack_bytes, page)) {
        as_stack_give(base, map_bytes, task->stack_bytes,
                      from_arena);
        return -1;
    }
    task->stack_base = base;
    task->stack_from_arena = from_arena;
    return 0;
}
long long nx2_async_spawn(long long call, long long cleanup,
                          long long env, long long own,
                          long long has_result,
                          long long stack_kb) {
    if (!call) return -EINVAL;
    /* Preemption safepoint: a spawn loop spends most time
       in seam code the handler will not interrupt; yield
       here when the quantum expired with work ready. */
    if (as_tls_task && as_tls_worker &&
        as_tls_task->lock_pins == 0 &&
        atomic_load(&as_tls_worker->preempt_pending)) {
        atomic_store(&as_tls_worker->preempt_pending, 0);
        atomic_fetch_add(&as_preemptions_a, 1);
        nx2_async_yield();
    }
    if (stack_kb <= 0) stack_kb = 64;
    /* Floor is one page (0.122; was 16 KiB): an explicit
       spawn_stack(job, 4) task holds a single stack page
       plus its guard. Shallow await-only jobs fit; deep
       calls/printing overflow into the guard and kill the
       process (documented), so the default stays 64. */
    if (stack_kb < 4) stack_kb = 4;
    if (stack_kb > 8192) stack_kb = 8192;
    long page = as_page_size_cached();
    size_t stack_bytes = (size_t)stack_kb * 1024;
    if ((page & (page - 1)) == 0) {
        stack_bytes = (stack_bytes + (size_t)page - 1) &
                      ~((size_t)page - 1);
    } else {
        stack_bytes = (stack_bytes + (size_t)page - 1) /
                      (size_t)page * (size_t)page;
    }
    Nx2Task *task = as_task_record();
    if (!task) return -ENOMEM;
    atomic_store(&task->state, AS_READY);
    task->has_result = has_result != 0;
    task->own = own != 0;
    atomic_store(&task->deadline_ms, -1);
    task->call = call;
    task->cleanup = cleanup;
    task->env = env;
    /* Lazy stack (field-bench phase 6): the stack is taken
       from the dispatching worker's cache at first dispatch
       (as_task_ensure_stack), not here. Spawn-all-then-run
       used to materialize every stack up front -- one guard
       mprotect per task (200k mprotects, ~2 s for 200k
       spawns from the main thread vs ~0.2 s spawning from a
       producer task whose stacks recycle). Now only tasks
       that have started hold stacks, so queued tasks cost a
       record + closure env, like Go. Spawn can therefore no
       longer fail on stack allocation; dispatch-time OOM
       cancels the task before it starts (cleanup runs
       exactly once, result 0), see as_run_one. */
    task->stack_bytes = (int)stack_bytes;
    task->stack_base = NULL;
    task->last_pipe_write = -1;
    task->stack_from_arena = 0;
    long long id = as_table_publish(&as_task_table,
                                    &as_tasks_len, task);
    if (id < 0) return -ENOMEM;
    int token = as_tls_current < 0;
    if (token) atomic_fetch_add(&as_inflight_a, 1);
    atomic_fetch_add(&as_live_a, 1);
    as_enqueue(id, 0);
    if (token) atomic_fetch_add(&as_inflight_a, -1);
    return id;
}
/* Post-completion cleanup by the receiving side
   (scheduler, or the direct-switch target's bookkeeping):
   stack returns to that worker's cache, joiner/select
   arrays are freed. The cold name/frames block and the
   record itself are retained for stale handles. No
   scheduler lock needed: the task is DONE and join
   registration is spinlock-guarded. Idempotent. */
static void as_free_stack(Nx2Task *task) {
    as_tsan_fiber_destroy(&task->tsan_fiber);
    /* A finished task was copied back in before it could
       resume; discard defensively so the buffer and the
       copied-now counters can never leak. */
    Nx2TaskCold *cold = atomic_load(&task->cold);
    if (cold && cold->stack_copy) {
        atomic_fetch_add(&as_stack_copied_now_a, -1);
        atomic_fetch_add(&as_stack_copy_bytes_a,
                         -(long long)cold->stack_copy_len);
        free(cold->stack_copy);
        cold->stack_copy = NULL;
        cold->stack_copy_len = 0;
    }
    if (task->stack_base) {
        as_stack_give(task->stack_base,
                      (size_t)task->stack_bytes +
                          (size_t)as_page_size_cached(),
                      task->stack_bytes,
                      task->stack_from_arena);
        task->stack_base = NULL;
    }
    if (task->joiners) free(task->joiners);
    task->joiners = NULL;
    task->joiners_len = task->joiners_cap = 0;
    if (task->select_ids) free(task->select_ids);
    task->select_ids = NULL;
    task->select_len = task->select_cap = 0;
}
/* ---- direct handoff switches ----
   A parking task (channel send/recv, select, join) whose
   waiter registration is already published direct-switches
   to the front READY started task on its worker -- usually
   the partner its completing operation just woke -- and a
   finishing task direct-switches to the front ready task
   (usually its joiner), instead of switching to the
   scheduler and being re-picked: one context switch per
   hop, no scheduler round trip, no as_lock. The receiving
   side settles the switcher's switch-out bookkeeping
   (as_direct_bookkeeping via direct_from): a parked
   switcher with a pending wake is claimed/enqueued exactly
   once, a finished switcher's stack is pooled. Chains are
   bounded for timer/global fairness and never taken under
   a stop condition, an expired deadline, or a pending
   preemption; the fallback is always the scheduler, which
   owns idle waiting, timer expiry and deadlock detection.
   A wake/cancel/timeout that claims the park before the
   switch (switch_state 2) returns without switching. */
static void as_tls_name_from(Nx2Task *target) {
    if (atomic_load(&target->name_len) > 0) {
        as_join_lock(target);
        Nx2TaskCold *cold = as_task_cold(target, 0);
        snprintf(as_tls_task_name, sizeof as_tls_task_name,
                 "%s", cold ? cold->name : "");
        as_join_unlock(target);
    } else {
        as_tls_task_name[0] = 0;
    }
}
static int as_direct_eligible(Nx2Worker *worker) {
    /* A pending preemption (quantum expired in seam code)
       is honoured once via the scheduler, then cleared:
       leaving it latched would disable direct handoff for
       the rest of the run after one deschedule. */
    int preempt_pending =
        atomic_exchange(&worker->preempt_pending, 0);
    if (preempt_pending ||
        atomic_load(&as_stop_code_a) ||
        atomic_load(&as_live_a) <= 0)
        return 0;
    long long limit = 64;
    long long next = atomic_load(&as_next_deadline_a);
    if (next >= 0 || atomic_load(&as_run_deadline_a) >= 0 ||
        atomic_load(&as_global.len) > 0)
        limit = 8;
    long long stop_task = atomic_load(&as_run_stop_task_a);
    Nx2Task *stop = stop_task >= 0 ? as_task(stop_task)
                                   : NULL;
    return worker->direct_hops < limit &&
           !(stop && atomic_load(&stop->state) == AS_DONE) &&
           !(next >= 0 && next <= now_ms());
}
/* Pick the direct-switch target: fused claim of the
   pending-wake task that switched to us, else the front
   READY started task. Settles any previous switcher that
   is not claimed. NULL means switch to the scheduler. */
static Nx2Task *as_direct_pick(Nx2Worker *worker,
                               long long *target_id,
                               int *fused) {
    *target_id = -1;
    *fused = 0;
    if (!as_direct_eligible(worker)) {
        as_direct_bookkeeping(worker);
        return NULL;
    }
    if (worker->direct_from >= 0) {
        /* Fused handoff: the task that direct-switched to
           us was woken by our completing operation and is
           pending (switch_state 2), not yet enqueued.
           Claim it straight to RUNNING: no enqueue/pop
           round trip, no ready accounting. The state CAS
           precedes clearing switch_state so a racing
           cancel/timeout wake sees either the pending
           claim or a running task, never a window. */
        long long prev_id = worker->direct_from;
        Nx2Task *prev = as_task(prev_id);
        if (prev && atomic_load(&prev->switch_state) == 2) {
            as_tsan_sync_join(prev);
            int state = AS_PARKED;
            if (atomic_cas(&prev->state, &state,
                           AS_RUNNING)) {
                worker->direct_from = -1;
                int sw = 2;
                atomic_cas(&prev->switch_state, &sw, 0);
                atomic_store(&prev->park_reason, AP_NONE);
                atomic_store(&prev->deadline_ms, -1);
                *target_id = prev_id;
                *fused = 1;
                return prev;
            }
        }
        as_direct_bookkeeping(worker);
    }
    Nx2Task *target = NULL;
    as_spin_lock(&worker->queue_lock);
    if (worker->local.len > 0) {
        long long front =
            worker->local.items[worker->local.head];
        Nx2Task *front_task = as_task(front);
        if (front_task &&
            atomic_load(&front_task->started) &&
            atomic_load(&front_task->state) == AS_READY) {
            *target_id = as_deque_pop_front(&worker->local);
            target = front_task;
        }
    }
    as_spin_unlock(&worker->queue_lock);
    if (target) {
        int expect = AS_READY;
        if (!atomic_cas(&target->state, &expect,
                        AS_RUNNING)) {
            /* Lost a claim race after popping: requeue at
               the back without touching ready accounting
               (the pop never decremented it). */
            as_spin_lock(&worker->queue_lock);
            if (as_deque_push(&worker->local, *target_id)) {
                as_spin_unlock(&worker->queue_lock);
                as_spin_lock(&as_global_lock);
                as_deque_push(&as_global, *target_id);
                as_spin_unlock(&as_global_lock);
            } else {
                as_spin_unlock(&worker->queue_lock);
            }
            *target_id = -1;
            return NULL;
        }
    }
    return target;
}
static void as_direct_switch_to(Nx2Worker *worker,
                                Nx2Task *task,
                                Nx2Task *target,
                                long long target_id,
                                int fused) {
    if (!fused) atomic_fetch_add(&as_ready_total, -1);
    atomic_store(&target->queued, 0);
    long long run_gen = atomic_load(&target->run_gen) + 1;
    atomic_store(&target->run_gen, run_gen);
    atomic_store(&worker->tasks_run,
                 atomic_load(&worker->tasks_run) + 1);
    atomic_store(&worker->preempted_id, -1);
    worker->dispatch_id = target_id;
    worker->dispatch_gen = run_gen;
    worker->direct_hops++;
    worker->direct_from = as_tls_current;
    as_tls_name_from(target);
    as_tls_current = target_id;
    as_tls_task = target;
    atomic_store(&worker->current, target_id);
    if (atomic_load(&as_preempt_on)) {
        long long now = atomic_load(&as_now_ns_cached_a);
        if (!now) now = as_now_ns();
        atomic_store(&worker->quantum_deadline_ns,
                     now + as_quantum_ms * 1000000LL);
    }
    atomic_store(&as_direct_handoffs_a,
                 atomic_load(&as_direct_handoffs_a) + 1);
    atomic_store(&as_switches_a,
                 atomic_load(&as_switches_a) + 1);
    as_stack_copy_in(target);
    as_ctx_switch(&task->ctx, &target->ctx,
                  &target->tsan_fiber);
}
static int as_park_stats(Nx2Task *task, int reason) {
    task->park_count++;
    task->total_park_ms +=
        (int)(as_now_ms_cached() - task->park_since_ms);
    if (task->park_since_ns) {
        static const int kinds[] = {
            0, 0, NXPROF_K_CHAN_SEND, NXPROF_K_CHAN_RECV,
            NXPROF_K_SELECT, NXPROF_K_JOIN, NXPROF_K_FD
        };
        long long since = task->park_since_ns;
        int depth = task->park_depth;
        uintptr_t frames[16];
        Nx2TaskCold *cold = as_task_cold(task, 0);
        if (cold && depth > 0)
            memcpy(frames, cold->park_frames, sizeof frames);
        else
            depth = 0;
        task->park_since_ns = 0;
        if (reason >= 2 && reason <= 6)
            nxprof_block_note_stack(
                kinds[reason], nxprof_now_ns() - since,
                frames, depth);
    }
    return atomic_load(&task->park_result);
}
/* Switch out of a registered park (state AS_PARKED,
   switch_state 1, waiter published, park_since_ms set).
   Returns the wake code. No locks held. */
static int as_park_direct_switch(Nx2Task *task, int reason) {
    Nx2Worker *worker = as_tls_worker;
    /* Claim an already-arrived wake, or a cancel/deadline
       that raced registration, without switching. The join
       lock serializes the self-claim against wake claims
       (as_wake_inner), so park_result is written once. */
    if (atomic_load(&task->switch_state) != 2) {
        int cancelled =
            atomic_load(&task->cancel_requested);
        long long deadline =
            atomic_load(&task->deadline_ms);
        if (cancelled ||
            (deadline >= 0 && deadline <= now_ms())) {
            as_join_lock(task);
            if (atomic_load(&task->switch_state) == 1) {
                atomic_store(&task->park_result,
                             cancelled ? 1 : 2);
                atomic_store(&task->switch_state, 2);
            }
            as_join_unlock(task);
        }
    }
    if (atomic_load(&task->switch_state) == 2) {
        as_tsan_sync_join(task);
        as_direct_bookkeeping(worker);
        int state = AS_PARKED;
        if (atomic_cas(&task->state, &state, AS_RUNNING)) {
            atomic_store(&task->switch_state, 0);
            atomic_store(&task->park_reason, AP_NONE);
            atomic_store(&task->deadline_ms, -1);
            return as_park_stats(task, reason);
        }
        /* Claimed READY by receiving bookkeeping: fall
           through and switch out via the scheduler. */
    }
    if (nxprof_block_enabled()) {
        uintptr_t frames[16];
        int depth = nxprof_capture(frames, NXPROF_DEPTH, 2);
        Nx2TaskCold *cold = as_task_cold(task, 1);
        if (cold && depth > 0) {
            task->park_depth = depth;
            memcpy(cold->park_frames, frames, sizeof frames);
            task->park_since_ns = nxprof_now_ns();
        }
    }
    long long target_id;
    int fused;
    Nx2Task *target = worker
        ? as_direct_pick(worker, &target_id, &fused) : NULL;
    /* TSan: switch-out publishes this stack to the
       receiving side (stack copy-out reads it there). */
    as_tsan_release(task);
    if (target) {
        as_direct_switch_to(worker, task, target,
                            target_id, fused);
    } else {
        if (worker) worker->direct_hops = 0;
        atomic_fetch_add(&as_switches_a, 1);
        as_ctx_switch(&task->ctx, &worker->sched_ctx,
                      &worker->tsan_fiber);
    }
    as_tsan_acquire(task); /* copy-in released before switch */
    /* Switch-out bookkeeping for the task that switched
       to us is deferred to our next park/yield/completion
       (or the scheduler backstop): in the ping-pong steady
       state that next park claims it directly as the fused
       target, with no enqueue/pop round trip. A pending
       wake is delayed at most until the next await point
       or preemption, like a runnext task. */
    return as_park_stats(task, reason);
}
/* Finishing task: direct-switch to the front ready task
   (its joiner when sole), else to the scheduler. The
   receiving side pools this task's stack via
   direct_from bookkeeping. Never returns. */
static void as_task_complete_switch(Nx2Task *task) {
    Nx2Worker *worker = as_tls_worker;
    long long target_id;
    int fused;
    Nx2Task *target = worker
        ? as_direct_pick(worker, &target_id, &fused) : NULL;
    if (target) {
        as_direct_switch_to(worker, task, target,
                            target_id, fused);
    } else {
        if (worker) worker->direct_hops = 0;
        atomic_fetch_add(&as_switches_a, 1);
        as_ctx_switch(&task->ctx, &worker->sched_ctx,
                      &worker->tsan_fiber);
    }
    abort(); /* a finished task is never resumed */
}
/* Park current task (caller holds as_lock, park fields
   set): sleep/fd parks, which keep the scheduler round
   trip for timer/epoll fairness. seq >= 0: waiter
   registered with that sequence; preset: state/
   switch_state set before publishing it. Returns the wake
   code with as_lock held. */
static int as_park_locked_seq(long long seq, int preset) {
    Nx2Task *task = as_tls_task;
    long long id = as_tls_current;
    int reason = atomic_load(&task->park_reason);
    if (seq < 0)
        seq = atomic_load(&task->park_seq) + 1;
    atomic_store(&task->park_seq, seq);
    task->park_since_ms = now_ms();
    task->park_depth = 0;
    task->park_since_ns = 0;
    if (reason == AP_FD) as_fd_waiters++;
    if (!preset) {
        atomic_store(&task->switch_state, 1);
        atomic_store(&task->state, AS_PARKED);
    }
    as_publish_deadline(atomic_load(&task->deadline_ms));
    /* Idle recheck only when nothing is ready: signalling
       an idle worker on every park made ping-pong pay a
       futex wake per hop at workers>1. */
    if (atomic_load(&as_ready_total) <= 0)
        as_broadcast_locked();
    pthread_mutex_unlock(&as_lock);
    /* Settle a previous direct switcher before parking. */
    as_direct_bookkeeping(as_tls_worker);
    if (nxprof_block_enabled() && reason != AP_SLEEP) {
        uintptr_t frames[16];
        int depth = nxprof_capture(frames, NXPROF_DEPTH, 2);
        long long since = nxprof_now_ns();
        pthread_mutex_lock(&as_lock);
        Nx2TaskCold *cold = as_task_cold(task, 1);
        if (cold && depth > 0) {
            task->park_depth = depth;
            memcpy(cold->park_frames, frames, sizeof frames);
            task->park_since_ns = since;
        }
        pthread_mutex_unlock(&as_lock);
    }
    atomic_fetch_add(&as_switches_a, 1);
    as_tsan_release(task); /* stack copy-out, see direct park */
    as_ctx_switch(&task->ctx, &as_tls_worker->sched_ctx,
                  &as_tls_worker->tsan_fiber);
    as_tsan_acquire(task);
    as_direct_bookkeeping(as_tls_worker);
    pthread_mutex_lock(&as_lock);
    task = as_task(id);
    task->park_count++;
    task->total_park_ms +=
        (int)(now_ms() - task->park_since_ms);
    if (task->park_since_ns) {
        static const int kinds[] = {
            0, 0, NXPROF_K_CHAN_SEND, NXPROF_K_CHAN_RECV,
            NXPROF_K_SELECT, NXPROF_K_JOIN, NXPROF_K_FD
        };
        long long since = task->park_since_ns;
        int depth = task->park_depth;
        uintptr_t frames[16];
        Nx2TaskCold *cold = as_task_cold(task, 0);
        if (cold && depth > 0)
            memcpy(frames, cold->park_frames, sizeof frames);
        else
            depth = 0;
        task->park_since_ns = 0;
        if (reason >= 2 && reason <= 6) {
            pthread_mutex_unlock(&as_lock);
            nxprof_block_note_stack(
                kinds[reason], nxprof_now_ns() - since,
                frames, depth);
            pthread_mutex_lock(&as_lock);
            task = as_task(id);
        }
    }
    return atomic_load(&task->park_result);
}
static int as_park_locked(void) {
    return as_park_locked_seq(-1, 0);
}
#endif /* __linux__ */
