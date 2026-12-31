/* SPDX-License-Identifier: MIT */
/* nx_host.c fragment (0.115 split): posix_fs_async.
   Channels, select, payload helpers, pipe/fd helpers,
   context registry, fiber pprof dumps, and the labelled
   -ENOSYS stubs for POSIX non-Linux. Included after
   posix_async_core.inc + posix_async_sched.inc; the
   Linux branch; stubs for other POSIX below. */
#if defined(__linux__)
/* ---- channels (0.119: per-channel lock) ----
   Every channel operation -- buffered and rendezvous
   claim/park, close/destroy, select registration -- takes
   only the channel lock (plus waiter join/queue locks for
   wake claims, idle signalling deferred until after
   release). A parking task direct-switches to the front
   ready task instead of round-tripping the scheduler
   (posix_async_spawn.inc). */
/* payload_tag (item 28-F): per-instantiation type identity
   (address of a static marker in async_chan_tag<T> in
   std/async.nx; aliases canonicalise to one instantiation,
   distinct same-size types get distinct markers).  Stored
   immutably at creation and validated on every transfer, so
   a forged AsyncChannel<U>.from_id over an AsyncChannel<T>
   channel with sizeof(U)==sizeof(T) but U!=T is -EINVAL
   before any byte copy, closing the same-size type
   confusion class-c sites.  Tag 0 is never a real marker. */
long long nx2_async_chan_create(long long capacity,
                                long long payload_size,
                                long long payload_tag) {
    if (capacity < 0 || capacity > 1048576) return -EINVAL;
    if (payload_size < 1 || payload_size > 4096)
        return -EINVAL;
    if (payload_tag == 0) return -EINVAL;
    Nx2Chan *chan = calloc(1, sizeof(Nx2Chan));
    if (!chan) return -ENOMEM;
    chan->used = 1;
    chan->capacity = capacity;
    chan->payload_size = payload_size;
    chan->payload_tag = payload_tag;
    if (capacity > 0) {
        chan->ring = calloc((size_t)capacity,
                            (size_t)payload_size);
        if (!chan->ring) {
            free(chan);
            return -ENOMEM;
        }
    }
    long long id = as_table_publish(&as_chan_table,
                                    &as_chans_len, chan);
    if (id < 0) {
        free(chan->ring);
        free(chan);
        return -ENOMEM;
    }
    return id;
}
/* ---- rendezvous claim/park ----
   Capacity-0 claim and park registration run under the
   channel lock only: try-claim and waiter registration are
   one critical section, so a partner cannot slip between
   them and both sides park. Park fields are written before
   the release store of AS_PARKED and the waiter published
   after it, so a claimer (channel lock), the timer scan
   (sequence recheck) and cancel observe a consistent park.
   Buffered claim/park below follows the same protocol. */
static int as_rendezvous_claim_locked(Nx2Chan *chan,
                                      long long id,
                                      long long addr,
                                      int is_send,
                                      int *need_signal) {
    *need_signal = 0;
    if (is_send && chan->closed) return 3;
    long long partner = is_send
        ? as_wait_pop_track(&chan->receivers, id,
                            AP_CHAN_RECV, 0)
        : as_wait_pop_track(&chan->senders, id,
                            AP_CHAN_SEND, 0);
    if (partner < 0) return chan->closed ? 3 : 4;
    Nx2Task *task = as_task(partner);
    if (is_send) {
        memcpy((void *)(uintptr_t)task->park_addr,
               (void *)(uintptr_t)addr,
               (size_t)chan->payload_size);
        memset((void *)(uintptr_t)addr, 0,
               (size_t)chan->payload_size);
    } else {
        memcpy((void *)(uintptr_t)addr,
               (void *)(uintptr_t)task->park_addr,
               (size_t)chan->payload_size);
        memset((void *)(uintptr_t)task->park_addr, 0,
               (size_t)chan->payload_size);
    }
    as_wake_deferred(partner, 6, need_signal);
    return 0;
}
static int as_rendezvous_try(long long id, long long addr,
                             int is_send) {
    Nx2Chan *chan = as_chan(id);
    if (!chan) return -EBADF;
    as_spin_lock(&chan->lock);
    int need_signal = 0;
    int rc = atomic_load(&chan->used)
        ? as_rendezvous_claim_locked(chan, id, addr, is_send,
                                     &need_signal)
        : -EBADF;
    as_spin_unlock(&chan->lock);
    as_enqueue_signal(0, need_signal);
    return rc;
}
static int as_chan_rendezvous_op(long long id, long long addr,
                                 long long timeout_ms,
                                 int is_send) {
    long long deadline =
        timeout_ms < 0 ? -1 : now_ms() + timeout_ms;
    for (;;) {
        Nx2Chan *chan = as_chan(id);
        if (!chan) return -EBADF;
        Nx2Task *task = as_tls_task;
        if (task) task->park_since_ms = as_now_ms_cached();
        as_spin_lock(&chan->lock);
        if (!atomic_load(&chan->used)) {
            as_spin_unlock(&chan->lock);
            return -EBADF;
        }
        int need_signal = 0;
        int rc = as_rendezvous_claim_locked(
            chan, id, addr, is_send, &need_signal);
        if (rc != 4) {
            as_spin_unlock(&chan->lock);
            as_enqueue_signal(0, need_signal);
            return rc;
        }
        if (!task) {
            as_spin_unlock(&chan->lock);
            if (deadline >= 0 && now_ms() >= deadline)
                return 2;
            struct timespec ts = {0, 1000000L};
            nanosleep(&ts, NULL);
            continue;
        }
        if (atomic_load(&task->cancel_requested)) {
            as_spin_unlock(&chan->lock);
            return 1;
        }
        if (deadline >= 0 && now_ms() >= deadline) {
            as_spin_unlock(&chan->lock);
            return 2;
        }
        int reason = is_send ? AP_CHAN_SEND : AP_CHAN_RECV;
        long long seq = atomic_load(&task->park_seq) + 1;
        atomic_store(&task->park_reason, reason);
        task->park_chan = id;
        task->park_addr = addr;
        atomic_store(&task->deadline_ms, deadline);
        atomic_store(&task->park_seq, seq);
        task->park_depth = 0;
        task->park_since_ns = 0;
        atomic_store(&task->switch_state, 1);
        atomic_store(&task->state, AS_PARKED);
        as_publish_deadline(deadline);
        int failed = as_wait_push_track(
            is_send ? &chan->senders : &chan->receivers,
            as_tls_current, seq, 0);
        if (failed) {
            atomic_store(&task->state, AS_RUNNING);
            atomic_store(&task->park_reason, AP_NONE);
            atomic_store(&task->deadline_ms, -1);
            as_spin_unlock(&chan->lock);
            return -ENOMEM;
        }
        if (is_send) {
            long long selector = as_wait_pop_track(
                &chan->selectors, id, AP_SELECT, 0);
            if (selector >= 0)
                as_wake_deferred(selector, 0, &need_signal);
        }
        as_spin_unlock(&chan->lock);
        as_enqueue_signal(0, need_signal);
        rc = as_park_direct_switch(task, reason);
        if (rc == 6) return 0;
        if (rc == 1 || rc == 3) return rc;
        if (rc == 2) {
            /* One last claim before reporting timeout: a
               partner may have landed with the deadline. */
            int last = as_rendezvous_try(id, addr, is_send);
            return last == 4 ? 2 : last;
        }
        /* Wake code 0 (close): loop and let the claim
           observe the closed channel. */
    }
}
/* Buffered send/recv under the channel lock only: ring
   transfer, waiter wake hints and park registration are
   one critical section, so no wakeup can slip between
   the would-block decision and waiter publication. The
   parking task then direct-switches (usually to the
   partner the last transfer woke). try_only returns 4
   instead of parking. Wake codes: 0 retry, 1 cancelled,
   2 timeout (one last claim before reporting), 3 closed. */
static int as_chan_buffered_op(long long id, long long addr,
                               long long timeout_ms,
                               int is_send, int try_only) {
    long long deadline =
        timeout_ms < 0 ? -1 : now_ms() + timeout_ms;
    int last_try = 0;
    for (;;) {
        Nx2Chan *chan = as_chan(id);
        if (!chan) return -EBADF;
        Nx2Task *task = as_tls_task;
        as_spin_lock(&chan->lock);
        if (!atomic_load(&chan->used)) {
            as_spin_unlock(&chan->lock);
            return -EBADF;
        }
        int rc = 4;
        int need_signal = 0;
        if (is_send && chan->closed) {
            rc = 3;
        } else if (is_send && chan->count < chan->capacity) {
            /* head<cap and count<cap: one subtract
               replaces the 64-bit division. */
            long long slot = chan->head + chan->count;
            if (slot >= chan->capacity) slot -= chan->capacity;
            memcpy(chan->ring + slot * chan->payload_size,
                   (void *)(uintptr_t)addr,
                   (size_t)chan->payload_size);
            memset((void *)(uintptr_t)addr, 0,
                   (size_t)chan->payload_size);
            chan->count++;
            if (chan->waiters > 0)
                as_wake_chan_deferred(chan, id,
                                      &need_signal);
            rc = 0;
        } else if (!is_send && chan->count > 0) {
            memcpy((void *)(uintptr_t)addr,
                   chan->ring + chan->head * chan->payload_size,
                   (size_t)chan->payload_size);
            memset(chan->ring +
                       chan->head * chan->payload_size,
                   0, (size_t)chan->payload_size);
            chan->head = chan->head + 1 == chan->capacity
                             ? 0 : chan->head + 1;
            chan->count--;
            if (chan->waiters > 0)
                as_wake_chan_deferred(chan, id,
                                      &need_signal);
            rc = 0;
        } else if (!is_send && chan->closed) {
            rc = 3;
        }
        if (rc != 4) {
            as_spin_unlock(&chan->lock);
            as_enqueue_signal(0, need_signal);
            return rc;
        }
        if (try_only || last_try) {
            as_spin_unlock(&chan->lock);
            return last_try ? 2 : 4;
        }
        if (!task) {
            as_spin_unlock(&chan->lock);
            if (deadline >= 0 && now_ms() >= deadline)
                return 2;
            struct timespec ts = {0, 1000000L};
            nanosleep(&ts, NULL);
            continue;
        }
        if (atomic_load(&task->cancel_requested)) {
            as_spin_unlock(&chan->lock);
            return 1;
        }
        if (deadline >= 0 && now_ms() >= deadline) {
            as_spin_unlock(&chan->lock);
            return 2;
        }
        int reason = is_send ? AP_CHAN_SEND : AP_CHAN_RECV;
        long long seq = atomic_load(&task->park_seq) + 1;
        task->park_since_ms = as_now_ms_cached();
        task->park_depth = 0;
        task->park_since_ns = 0;
        atomic_store(&task->park_reason, reason);
        task->park_chan = id;
        task->park_addr = addr;
        atomic_store(&task->deadline_ms, deadline);
        atomic_store(&task->park_seq, seq);
        atomic_store(&task->switch_state, 1);
        atomic_store(&task->state, AS_PARKED);
        as_publish_deadline(deadline);
        int failed = as_wait_push(
            is_send ? &chan->senders : &chan->receivers,
            as_tls_current, seq);
        if (failed) {
            atomic_store(&task->state, AS_RUNNING);
            atomic_store(&task->switch_state, 0);
            atomic_store(&task->park_reason, AP_NONE);
            atomic_store(&task->deadline_ms, -1);
            as_spin_unlock(&chan->lock);
            return -ENOMEM;
        }
        chan->waiters++;
        as_spin_unlock(&chan->lock);
        rc = as_park_direct_switch(task, reason);
        if (rc == 6) return 0;
        if (rc == 1 || rc == 3) return rc;
        if (rc == 2) last_try = 1;
        /* Wake code 0: loop and retry the transfer. */
    }
}
int nx2_async_chan_try_send(long long id, long long addr,
                            long long payload_size,
                            long long payload_tag) {
    Nx2Chan *peek = as_chan(id);
    if (!peek) return -EBADF;
    if (peek->payload_size != payload_size ||
        peek->payload_tag != payload_tag) return -EINVAL;
    if (peek->capacity == 0)
        return as_rendezvous_try(id, addr, 1);
    return as_chan_buffered_op(id, addr, 0, 1, 1);
}
int nx2_async_chan_try_recv(long long id, long long addr,
                            long long payload_size,
                            long long payload_tag) {
    Nx2Chan *peek = as_chan(id);
    if (!peek) return -EBADF;
    if (peek->payload_size != payload_size ||
        peek->payload_tag != payload_tag) return -EINVAL;
    if (peek->capacity == 0)
        return as_rendezvous_try(id, addr, 0);
    return as_chan_buffered_op(id, addr, 0, 0, 1);
}
int nx2_async_chan_send(long long id, long long addr,
                        long long timeout_ms,
                        long long payload_size,
                        long long payload_tag) {
    Nx2Chan *peek = as_chan(id);
    if (!peek) return -EBADF;
    if (peek->payload_size != payload_size ||
        peek->payload_tag != payload_tag) return -EINVAL;
    if (peek->capacity == 0)
        return as_chan_rendezvous_op(id, addr, timeout_ms, 1);
    return as_chan_buffered_op(id, addr, timeout_ms, 1, 0);
}
int nx2_async_chan_recv(long long id, long long addr,
                        long long timeout_ms,
                        long long payload_size,
                        long long payload_tag) {
    Nx2Chan *peek = as_chan(id);
    if (!peek) return -EBADF;
    if (peek->payload_size != payload_size ||
        peek->payload_tag != payload_tag) return -EINVAL;
    if (peek->capacity == 0)
        return as_chan_rendezvous_op(id, addr, timeout_ms, 0);
    return as_chan_buffered_op(id, addr, timeout_ms, 0, 0);
}
int nx2_async_chan_close(long long id) {
    Nx2Chan *chan = as_chan(id);
    if (!chan) return -EBADF;
    int need_signal = 0;
    as_spin_lock(&chan->lock);
    if (atomic_load(&chan->used) && !chan->closed) {
        chan->closed = 1;
        as_wake_all_chan_deferred(chan, id, &need_signal);
    chan->waiters = 0;
    }
    as_spin_unlock(&chan->lock);
    as_enqueue_signal(0, need_signal);
    return 0;
}
long long nx2_async_chan_len(long long id) {
    Nx2Chan *chan = as_chan(id);
    if (!chan) return -EBADF;
    as_spin_lock(&chan->lock);
    long long n = atomic_load(&chan->used) ? chan->count
                                           : -EBADF;
    as_spin_unlock(&chan->lock);
    return n;
}
long long nx2_async_chan_cap(long long id) {
    Nx2Chan *chan = as_chan(id);
    if (!chan) return -EBADF;
    as_spin_lock(&chan->lock);
    long long n = atomic_load(&chan->used) ? chan->capacity
                                           : -EBADF;
    as_spin_unlock(&chan->lock);
    return n;
}
int nx2_async_chan_closed(long long id) {
    Nx2Chan *chan = as_chan(id);
    if (!chan) return -EBADF;
    as_spin_lock(&chan->lock);
    int n = atomic_load(&chan->used) ? chan->closed : -EBADF;
    as_spin_unlock(&chan->lock);
    return n;
}
/* Returns payloads still buffered (destructors cannot run
   from C; drain first or they leak, labelled). Waiters are
   woken and observe closed. Handles are stale afterwards. */
long long nx2_async_chan_destroy(long long id) {
    Nx2Chan *chan = as_chan(id);
    if (!chan) return -EBADF;
    int need_signal = 0;
    as_spin_lock(&chan->lock);
    if (!atomic_load(&chan->used)) {
        as_spin_unlock(&chan->lock);
        return -EBADF;
    }
    long long remaining = chan->count;
    chan->closed = 1;
    chan->count = 0;
    chan->head = 0;
    free(chan->ring);
    chan->ring = NULL;
    as_wake_all_chan_deferred(chan, id, &need_signal);
    chan->waiters = 0;
    atomic_store(&chan->used, 0); /* stale: -EBADF */
    as_spin_unlock(&chan->lock);
    as_enqueue_signal(0, need_signal);
    return remaining;
}
/* Select staging is per task (TLS outside tasks), so
   concurrent selects on different workers cannot clash. */
int nx2_async_select_clear(void) {
    if (as_tls_task) as_tls_task->select_len = 0;
    else as_tls_select_len = 0;
    return 0;
}
int nx2_async_select_add(long long chan_id) {
    if (!as_chan(chan_id)) return -EBADF;
    if (as_tls_task) {
        Nx2Task *task = as_tls_task;
        if (as_grow_int((void **)&task->select_ids,
                        &task->select_cap,
                        task->select_len + 1,
                        sizeof(long long)))
            return -ENOMEM;
        task->select_ids[task->select_len++] = chan_id;
    } else {
        if (as_grow((void **)&as_tls_select,
                    &as_tls_select_cap,
                    as_tls_select_len + 1, sizeof(long long)))
            return -ENOMEM;
        as_tls_select[as_tls_select_len++] = chan_id;
    }
    return 0;
}
int nx2_async_select_wait(long long timeout_ms) {
    Nx2Task *task = as_tls_task;
    if (!task) {
        long long nap = timeout_ms < 0 ? 1
            : timeout_ms > 1 ? 1 : timeout_ms;
        if (nap > 0) {
            struct timespec ts = {0, nap * 1000000L};
            nanosleep(&ts, NULL);
        }
        return 0;
    }
    if (atomic_load(&task->cancel_requested)) return 1;
    /* Preset the park before publishing selector waiters:
       a sender registering under the channel lock only may
       pop and wake this selector before it switches out,
       and validation requires PARKED+seq. No as_lock: the
       park direct-switches to the front ready task. */
    long long deadline =
        timeout_ms < 0 ? -1 : now_ms() + timeout_ms;
    task->park_since_ms = as_now_ms_cached();
    task->park_depth = 0;
    task->park_since_ns = 0;
    atomic_store(&task->park_reason, AP_SELECT);
    task->park_chan = -1;
    atomic_store(&task->deadline_ms, deadline);
    long long seq = atomic_load(&task->park_seq) + 1;
    atomic_store(&task->park_seq, seq);
    atomic_store(&task->switch_state, 1);
    atomic_store(&task->state, AS_PARKED);
    as_publish_deadline(deadline);
    /* Registration and readiness in one lock acquisition
       per channel (0.122; was register-all then recheck-all,
       two locks per channel). A sender that completed
       between the caller's scan and registration found no
       selector to wake (buffered value in the ring, or a
       rendezvous sender now parked): that state is observed
       under the same lock that publishes the waiter, and
       any later transition wakes through the waiter, so
       one pass is exact. A value/sender ready stops
       registration early (the caller rescans; unregistered
       channels need no waiter for this park, stale entries
       are seq-validated). Closed alone is NOT ready: with
       one closed and one open channel the old recheck
       self-woke forever and the caller busy-spun rescanning
       until the open channel delivered. Ready-on-closed
       only when every selected channel was closed at its
       registration (a later close wakes via the waiter),
       so the caller can report all-closed instead of
       parking with nothing left to wake it. */
    int ready = 0, all_closed = task->select_len > 0;
    for (int i = 0; i < task->select_len; i++) {
        Nx2Chan *chan = as_chan(task->select_ids[i]);
        if (!chan) { all_closed = 0; continue; }
        as_spin_lock(&chan->lock);
        int used = atomic_load(&chan->used);
        /* live_entries mirrors only buffered queues. */
        int failed = used &&
            as_wait_push_track(&chan->selectors,
                               as_tls_current, seq,
                               chan->capacity > 0);
        if (!failed && used && chan->capacity > 0)
            chan->waiters++;
        if (!used || !chan->closed) all_closed = 0;
        if (used && (chan->count > 0 ||
                     (chan->capacity == 0 &&
                      chan->senders.head < chan->senders.len)))
            ready = 1;
        as_spin_unlock(&chan->lock);
        if (failed) {
            atomic_store(&task->state, AS_RUNNING);
            atomic_store(&task->switch_state, 0);
            atomic_store(&task->park_reason, AP_NONE);
            atomic_store(&task->deadline_ms, -1);
            return -ENOMEM;
        }
        if (ready) break;
    }
    if (all_closed) ready = 1;
    if (ready) {
        as_join_lock(task);
        if (atomic_load(&task->switch_state) == 1) {
            atomic_store(&task->park_result, 0);
            atomic_store(&task->switch_state, 2);
        }
        as_join_unlock(task);
    }
    return as_park_direct_switch(task, AP_SELECT);
}
static long long as_select_cursor_a;
long long nx2_async_select_cursor(void) {
    return atomic_fetch_add(&as_select_cursor_a, 1);
}
/* ---- unsafe payload helpers for std/async.nx ---- */
long long nx2_async_ptr_read(long long addr, long long offset) {
    long long value;
    memcpy(&value, (char *)(uintptr_t)addr + offset,
           sizeof value);
    return value;
}
int nx2_async_ptr_write(long long addr, long long offset,
                        long long value) {
    memcpy((char *)(uintptr_t)addr + offset, &value,
           sizeof value);
    return 0;
}
#if defined(__GNUC__) || defined(__clang__)
__attribute__((weak)) extern void *nix_rt_calloc(size_t, size_t);
__attribute__((weak)) extern void nix_rt_free(void *);
#endif
/* Channel payload slots (0.119 pooling): 16-byte header
   {size, magic} before the slot; small slots recycle
   through a per-thread cache instead of calloc/free per
   recv. Audit mode (--audit-heap) bypasses the cache so
   every slot stays individually tracked. */
#define NX2_SLOT_MAGIC 0x4e58534c4f543119LL
static _Thread_local void *as_slot_cache[32];
static _Thread_local int as_slot_cache_len[32];
long long nx2_async_alloc(long long size) {
    if (size < 1 || size > 1048576) return 0;
    long long rounded = (size + 7) & ~7LL;
#if defined(__GNUC__) || defined(__clang__)
    if (nix_rt_calloc) {
        char *base = nix_rt_calloc(1, (size_t)rounded + 16);
        if (!base) return 0;
        memcpy(base, &rounded, 8);
        long long magic = NX2_SLOT_MAGIC;
        memcpy(base + 8, &magic, 8);
        return (long long)(uintptr_t)(base + 16);
    }
#endif
    if (rounded <= 256) {
        int cls = (int)(rounded / 8 - 1);
        if (as_slot_cache_len[cls] > 0) {
            char *base = as_slot_cache[cls];
            as_slot_cache[cls] =
                *(void **)(base + 16);
            as_slot_cache_len[cls]--;
            memset(base + 16, 0, (size_t)rounded);
            return (long long)(uintptr_t)(base + 16);
        }
    }
    char *base = calloc(1, (size_t)rounded + 16);
    if (!base) return 0;
    memcpy(base, &rounded, 8);
    long long magic = NX2_SLOT_MAGIC;
    memcpy(base + 8, &magic, 8);
    return (long long)(uintptr_t)(base + 16);
}
int nx2_async_free(long long addr) {
    if (!addr) return 0;
    char *base = (char *)(uintptr_t)addr - 16;
    long long rounded, magic;
    memcpy(&rounded, base, 8);
    memcpy(&magic, base + 8, 8);
    if (magic != NX2_SLOT_MAGIC) return -EINVAL;
#if defined(__GNUC__) || defined(__clang__)
    if (nix_rt_free) {
        nix_rt_free(base);
        return 0;
    }
#endif
    if (rounded >= 8 && rounded <= 256) {
        int cls = (int)(rounded / 8 - 1);
        if (as_slot_cache_len[cls] < 64) {
            *(void **)(base + 16) = as_slot_cache[cls];
            as_slot_cache[cls] = base;
            as_slot_cache_len[cls]++;
            return 0;
        }
    }
    free(base);
    return 0;
}
/* After async_payload_take moves T out of the fabricated
   Option descriptor, detach the descriptor from the slot
   and recycle the slot exactly once, in the seam. */
int nx2_async_payload_detach(long long box, long long slot) {
    long long *descriptor = (long long *)(uintptr_t)box;
    if (descriptor[0] != slot) return -EINVAL;
    descriptor[0] = 0;
    descriptor[1] = 0;
    descriptor[2] = 0;
    return nx2_async_free(slot);
}
/* Pipe pair; write fd is per task (TLS outside tasks). */
int nx2_async_pipe(void) {
    int fds[2];
    if (pipe(fds)) return nx2_neg_errno();
    fcntl(fds[0], F_SETFD, FD_CLOEXEC);
    fcntl(fds[1], F_SETFD, FD_CLOEXEC);
    if (as_tls_task) as_tls_task->last_pipe_write = fds[1];
    else as_tls_pipe_write = fds[1];
    return fds[0];
}
int nx2_async_pipe_write_fd(void) {
    return as_tls_task ? (int)as_tls_task->last_pipe_write
                       : (int)as_tls_pipe_write;
}
int nx2_async_fd_write_byte(int fd, int byte) {
    unsigned char value = (unsigned char)byte;
    ssize_t n;
    do { n = write(fd, &value, 1); }
    while (n < 0 && errno == EINTR);
    return n == 1 ? 0 : nx2_neg_errno();
}
int nx2_async_fd_read_byte(int fd) {
    unsigned char value;
    ssize_t n;
    do { n = read(fd, &value, 1); }
    while (n < 0 && errno == EINTR);
    if (n == 1) return value;
    return n == 0 ? -1 : nx2_neg_errno();
}
int nx2_async_fd_close(int fd) {
    pthread_mutex_lock(&as_lock);
    if (as_epoll_fd >= 0)
        epoll_ctl(as_epoll_fd, EPOLL_CTL_DEL, fd, NULL);
    pthread_mutex_unlock(&as_lock);
    return close(fd) ? nx2_neg_errno() : 0;
}
int nx2_async_fd_set_nonblocking(int fd, int on) {
    int flags = fcntl(fd, F_GETFL);
    if (flags < 0) return nx2_neg_errno();
    flags = on ? flags | O_NONBLOCK : flags & ~O_NONBLOCK;
    return fcntl(fd, F_SETFL, flags) ? nx2_neg_errno() : 0;
}
/* Current-context registry (0.92): per task in a fiber,
   thread-local outside; 0 = none. */
long long nx2_ctx_current_get(void) {
    return as_tls_task ? as_tls_task->ctx_state : nx2_ctx_tls;
}
int nx2_ctx_current_set(long long state) {
    if (as_tls_task) as_tls_task->ctx_state = state;
    else nx2_ctx_tls = state;
    return 0;
}
/* Fiber pprof dumps (0.91/0.110), now under as_lock so a
   dump racing parallel workers reads a consistent table.
   Names are snapshotted under the join lock (set_name
   writes the cold block under the same lock). */
static void as_task_name_copy(Nx2Task *task, char *buf,
                              size_t size,
                              const char *fallback) {
    as_join_lock(task);
    Nx2TaskCold *cold = as_task_cold(task, 0);
    snprintf(buf, size, "%s",
             cold && cold->name[0] ? cold->name : fallback);
    as_join_unlock(task);
}
int nx2_pprof_fibers(void) {
    out_len = 0;
    char line[512];
    pthread_mutex_lock(&as_lock);
    snprintf(line, sizeof line,
             "fibers: %lld live, %lld switches, current %lld\n"
             "id state park deadline_ms stack_bytes wait_ms "
             "total_park_ms parks name\n",
             atomic_load(&as_live_a),
             atomic_load(&as_switches_a),
             as_tls_current);
    if (buf_append(&out_buf, &out_len, &out_cap, line,
                   strlen(line))) {
        pthread_mutex_unlock(&as_lock);
        return -ENOMEM;
    }
    static const char *states[] = {"ready", "running",
                                   "parked", "done"};
    static const char *parks[] = {"-", "sleep", "chan-send",
                                  "chan-recv", "select",
                                  "join", "fd"};
    for (long long i = 0; i < atomic_load(&as_tasks_len); i++) {
        Nx2Task *task = as_task(i);
        if (!task) continue;
        int task_state = atomic_load(&task->state);
        const char *state = task_state >= 0 &&
                            task_state <= 3
                                ? states[task_state] : "?";
        int reason = atomic_load(&task->park_reason);
        const char *park = reason >= 0 && reason <= 6
                               ? parks[reason] : "?";
        long long wait_ms = task_state == AS_PARKED
            ? now_ms() - task->park_since_ms : 0;
        char name[64];
        as_task_name_copy(task, name, sizeof name, "-");
        snprintf(line, sizeof line,
                 "%lld %s %s %lld %lld %lld %lld %lld %s\n",
                 i, state, park,
                 atomic_load(&task->deadline_ms),
                 (long long)task->stack_bytes, wait_ms,
                 (long long)task->total_park_ms,
                 (long long)task->park_count, name);
        if (buf_append(&out_buf, &out_len, &out_cap, line,
                       strlen(line))) {
            pthread_mutex_unlock(&as_lock);
            return -ENOMEM;
        }
    }
    pthread_mutex_unlock(&as_lock);
    return (int)out_len;
}
int nx2_profile_fibers_folded(void) {
    out_len = 0;
    const char *comment =
        "# nix-profile fiber folded value=count\n";
    if (buf_append(&out_buf, &out_len, &out_cap, comment,
                   strlen(comment)))
        return -ENOMEM;
    static const char *states[] = {"ready", "running",
                                   "parked", "done"};
    static const char *parks[] = {"-", "sleep", "chan-send",
                                  "chan-recv", "select",
                                  "join", "fd"};
    char line[512];
    pthread_mutex_lock(&as_lock);
    for (long long i = 0; i < atomic_load(&as_tasks_len); i++) {
        Nx2Task *task = as_task(i);
        if (!task || atomic_load(&task->state) == AS_DONE) continue;
        int task_state = atomic_load(&task->state);
        const char *state = task_state >= 0 &&
                            task_state <= 3
                                ? states[task_state] : "?";
        int reason = atomic_load(&task->park_reason);
        const char *park = reason >= 0 && reason <= 6
                               ? parks[reason] : "?";
        char name[64];
        as_task_name_copy(task, name, sizeof name,
                          "unnamed");
        for (char *p = name; *p; p++)
            if (*p == ' ' || *p == ';' || *p == '\n')
                *p = '_';
        snprintf(line, sizeof line, "fiber;%s;%s;%s 1\n",
                 state, park, name);
        if (buf_append(&out_buf, &out_len, &out_cap, line,
                       strlen(line))) {
            pthread_mutex_unlock(&as_lock);
            return -ENOMEM;
        }
    }
    pthread_mutex_unlock(&as_lock);
    return (int)out_len;
}
int nx2_profile_fibers_proto(void) {
    static NxProfStack rows[1024];
    nxprof_zero(rows, sizeof rows);
    size_t used = 0;
    pthread_mutex_lock(&as_lock);
    for (long long i = 0; i < atomic_load(&as_tasks_len) && used < 1024; i++) {
        Nx2Task *task = as_task(i);
        if (!task || atomic_load(&task->state) == AS_DONE) continue;
        NxProfStack *row = &rows[used++];
        row->state = 2;
        row->kind = 0;
        row->v[0] = 1;
        Nx2TaskCold *cold = as_task_cold(task, 0);
        if (task->park_depth > 0 && cold) {
            row->depth = task->park_depth;
            for (int f = 0; f < task->park_depth; f++)
                row->frames[f] = cold->park_frames[f];
        } else {
            row->depth = 1;
            row->frames[0] = task->call
                ? (uintptr_t)task->call
                : (uintptr_t)as_task_entry;
        }
    }
    pthread_mutex_unlock(&as_lock);
    static const NxProfValueType types[] = {
        {"goroutine", "count"}
    };
    return nxprof_dump_proto(rows, 1024, 0, 0, types, 1, 1,
                             0, 0, 0, NULL, NULL, 0);
}
#else /* POSIX non-Linux: labelled -ENOSYS (0.78) */
#if defined(__clang__) || defined(__GNUC__)
_Pragma("GCC diagnostic push")
_Pragma("GCC diagnostic ignored \"-Wunused-parameter\"")
#endif
#define NX2_ASYNC_STUB_I(name, args) \
    int name args { return -38; }
#define NX2_ASYNC_STUB_LL(name, args) \
    long long name args { return -38; }
NX2_ASYNC_STUB_I(nx2_async_supported, (void))
NX2_ASYNC_STUB_LL(nx2_async_now_ms, (void))
NX2_ASYNC_STUB_LL(nx2_async_current, (void))
NX2_ASYNC_STUB_LL(nx2_async_live_tasks, (void))
NX2_ASYNC_STUB_LL(nx2_async_switches, (void))
NX2_ASYNC_STUB_LL(nx2_async_stack_bytes, (void))
NX2_ASYNC_STUB_I(nx2_async_runtime_create, (void))
NX2_ASYNC_STUB_LL(nx2_async_spawn,
    (long long a, long long b, long long c, long long d,
     long long e, long long f))
NX2_ASYNC_STUB_I(nx2_async_run, (void))
NX2_ASYNC_STUB_I(nx2_async_yield, (void))
NX2_ASYNC_STUB_I(nx2_async_sleep_ms, (long long ms))
NX2_ASYNC_STUB_I(nx2_async_cancelled, (void))
NX2_ASYNC_STUB_I(nx2_async_cancel, (long long id))
NX2_ASYNC_STUB_I(nx2_async_task_state, (long long id))
NX2_ASYNC_STUB_LL(nx2_async_result, (long long id))
NX2_ASYNC_STUB_I(nx2_async_join, (long long id, long long ms))
NX2_ASYNC_STUB_I(nx2_async_await_fd,
    (int fd, int ev, long long ms))
NX2_ASYNC_STUB_LL(nx2_async_chan_create,
    (long long cap, long long ps, long long pt))
NX2_ASYNC_STUB_I(nx2_async_chan_try_send,
    (long long id, long long a, long long ps, long long pt))
NX2_ASYNC_STUB_I(nx2_async_chan_try_recv,
    (long long id, long long a, long long ps, long long pt))
NX2_ASYNC_STUB_I(nx2_async_chan_send,
    (long long id, long long a, long long ms, long long ps,
     long long pt))
NX2_ASYNC_STUB_I(nx2_async_chan_recv,
    (long long id, long long a, long long ms, long long ps,
     long long pt))
NX2_ASYNC_STUB_I(nx2_async_chan_close, (long long id))
NX2_ASYNC_STUB_LL(nx2_async_chan_len, (long long id))
NX2_ASYNC_STUB_LL(nx2_async_chan_cap, (long long id))
NX2_ASYNC_STUB_I(nx2_async_chan_closed, (long long id))
NX2_ASYNC_STUB_LL(nx2_async_chan_destroy, (long long id))
NX2_ASYNC_STUB_I(nx2_async_select_clear, (void))
NX2_ASYNC_STUB_I(nx2_async_select_add, (long long id))
NX2_ASYNC_STUB_I(nx2_async_select_wait, (long long ms))
NX2_ASYNC_STUB_LL(nx2_async_select_cursor, (void))
NX2_ASYNC_STUB_LL(nx2_async_ptr_read,
    (long long a, long long o))
NX2_ASYNC_STUB_I(nx2_async_ptr_write,
    (long long a, long long o, long long v))
NX2_ASYNC_STUB_LL(nx2_async_alloc, (long long size))
NX2_ASYNC_STUB_I(nx2_async_free, (long long addr))
NX2_ASYNC_STUB_I(nx2_async_payload_detach,
                (long long box, long long slot))
NX2_ASYNC_STUB_I(nx2_async_pipe, (void))
NX2_ASYNC_STUB_I(nx2_async_pipe_write_fd, (void))
NX2_ASYNC_STUB_I(nx2_async_fd_write_byte, (int fd, int byte))
NX2_ASYNC_STUB_I(nx2_async_fd_read_byte, (int fd))
NX2_ASYNC_STUB_I(nx2_async_fd_close, (int fd))
NX2_ASYNC_STUB_I(nx2_async_fd_set_nonblocking,
    (int fd, int on))
NX2_ASYNC_STUB_I(nx2_async_set_workers, (long long n))
NX2_ASYNC_STUB_LL(nx2_async_workers, (void))
NX2_ASYNC_STUB_I(nx2_async_set_preemption,
    (long long on, long long quantum_ms))
NX2_ASYNC_STUB_I(nx2_async_set_stack_copy, (long long on))
NX2_ASYNC_STUB_I(nx2_async_preemption_enabled, (void))
NX2_ASYNC_STUB_LL(nx2_async_stat, (long long kind))
NX2_ASYNC_STUB_LL(nx2_async_worker_tasks, (long long index))
NX2_ASYNC_STUB_LL(nx2_panic_task_id, (void))
const char *nx2_panic_task_name(void) { return NULL; }
NX2_ASYNC_STUB_I(nx2_async_set_name,
    (long long id, const char *name))
NX2_ASYNC_STUB_I(nx2_pprof_fibers, (void))
NX2_ASYNC_STUB_I(nx2_profile_fibers_folded, (void))
NX2_ASYNC_STUB_I(nx2_profile_fibers_proto, (void))
#if defined(__clang__) || defined(__GNUC__)
_Pragma("GCC diagnostic pop")
#endif
long long nx2_async_owner_id(void) {
    return nx2_thread_ident();
}
void nx2_async_lock_pin(int delta) { (void)delta; }
static _Thread_local long long nx2_ctx_tls_stub;
long long nx2_ctx_current_get(void) {
    return nx2_ctx_tls_stub;
}
int nx2_ctx_current_set(long long s) {
    nx2_ctx_tls_stub = s;
    return 0;
}
#undef NX2_ASYNC_STUB_I
#undef NX2_ASYNC_STUB_LL
#endif
