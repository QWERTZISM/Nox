/* SPDX-License-Identifier: MIT */
/* nx_host.c fragment (0.115 split): posix_async_sched.
   Worker loop, work stealing, run/yield/sleep/cancel/
   join/fd-await. Included after posix_async_spawn.inc,
   Linux only. 0.119: workers pick from their own deque
   under its queue lock and run/yield/complete without
   as_lock; join parks/wakes direct without as_lock too.
   The slow path (timers, global queue, stealing, idle
   wait, deadlock) still serializes on as_lock. */
#if defined(__linux__)
/* Expire timers; returns count woken. Caller holds lock and
   only calls when now >= next deadline. Recomputes the
   next-deadline atomic and fd waiter count. */
static int as_expire_locked(long long now) {
    int woken = 0;
    long long next = -1;
    int fd_waiters = 0;
    /* Rescan while lock-free parkers publish deadlines
       during the scan (generation bump after PARKED):
       storing the first scan's next would orphan a park
       the scan passed before its PARKED store. Bounded:
       after 4 rescans store the earlier of the computed
       next and the published hint, which re-triggers
       expiry promptly instead of orphaning. */
    for (int attempt = 0;; attempt++) {
    long long gen = atomic_load(&as_deadline_gen_a);
    next = -1;
    fd_waiters = 0;
    long long n = atomic_load(&as_tasks_len);
    for (long long i = 0; i < n; i++) {
        Nx2Task *task = as_task(i);
        if (!task) continue;
        /* Rendezvous parkers publish park fields without
           as_lock: fields are written before the release
           store of PARKED, and the sequence recheck drops
           a stale PARKED read from a previous park. */
        long long seq = atomic_load(&task->park_seq);
        if (atomic_load(&task->state) != AS_PARKED) continue;
        int reason = atomic_load(&task->park_reason);
        long long deadline = atomic_load(&task->deadline_ms);
        if (atomic_load(&task->park_seq) != seq) continue;
        if (reason == AP_FD) fd_waiters++;
        if (deadline < 0) continue;
        if (now >= deadline) {
            as_wake_locked(i, reason == AP_SLEEP ? 0 : 2);
            woken++;
        } else if (next < 0 || deadline < next) {
            next = deadline;
        }
    }
    if (atomic_load(&as_deadline_gen_a) == gen) break;
    if (attempt >= 4) {
        long long hint = atomic_load(&as_next_deadline_a);
        if (hint >= 0 && (next < 0 || hint < next))
            next = hint;
        break;
    }
    }
    as_fd_waiters = fd_waiters;
    atomic_store(&as_next_deadline_a, next);
    return woken;
}
/* Slow-path pick: caller holds as_lock; queue locks are
   taken inside it (as_lock -> queue lock order). */
static long long as_pick_locked(Nx2Worker *worker) {
    as_spin_lock(&worker->queue_lock);
    long long id = as_deque_pop_front(&worker->local);
    as_spin_unlock(&worker->queue_lock);
    if (id >= 0) {
        atomic_fetch_add(&as_ready_total, -1);
        atomic_fetch_add(&as_inflight_a, 1);
        return id;
    }
    /* Batch global -> local to cut lock traffic, but never
       hoard past a fair share: taking all 16 when only a
       few tasks exist starves peer workers (steal needs a
       victim queue of >= 2, so 2 chunk tasks on 2 workers
       both landed on worker 0 and ran serially). */
    long long batch[16];
    size_t take = 0;
    as_spin_lock(&as_global_lock);
    size_t fair = (as_global.len +
                   (size_t)as_workers_config - 1) /
                  (size_t)as_workers_config;
    if (fair < 1) fair = 1;
    if (fair > 16) fair = 16;
    while (take < fair &&
           (batch[take] = as_deque_pop_front(&as_global)) >= 0)
        take++;
    as_spin_unlock(&as_global_lock);
    if (take) {
        as_spin_lock(&worker->queue_lock);
        for (size_t i = 0; i < take; i++)
            as_deque_push(&worker->local, batch[i]);
        id = as_deque_pop_front(&worker->local);
        as_spin_unlock(&worker->queue_lock);
        atomic_fetch_add(&as_ready_total, -1);
        atomic_fetch_add(&as_inflight_a, 1);
        return id;
    }
    /* Steal half (<=32) from the busiest peer deque. */
    Nx2Worker *victim = NULL;
    size_t victim_len = 0;
    for (int i = 0; i < AS_MAX_WORKERS; i++) {
        Nx2Worker *peer = &as_workers[i];
        if (peer == worker || !atomic_load(&peer->active))
            continue;
        size_t len = atomic_load(&peer->local.len);
        if (len > victim_len) {
            victim = peer;
            victim_len = len;
        }
    }
    /* A sole ready task on an idle peer's deque is
       stealable too: the peer is not running it, and
       leaving it there strands it behind the idle wait
       (ready_total > 0 also blocks deadlock exit). */
    if (victim && (victim_len >= 2 ||
                   (victim_len >= 1 && victim->idle))) {
        /* Queue locks in worker-index order. */
        Nx2Worker *first = worker->index < victim->index
            ? worker : victim;
        Nx2Worker *second = first == worker ? victim : worker;
        as_spin_lock(&first->queue_lock);
        as_spin_lock(&second->queue_lock);
        size_t take_n = (victim->local.len + 1) / 2;
        if (take_n > 32) take_n = 32;
        size_t moved = 0;
        for (size_t i = 0; i < take_n; i++) {
            long long stolen =
                as_deque_pop_front(&victim->local);
            if (stolen < 0) break;
            if (as_deque_push(&worker->local, stolen)) {
                as_deque_push(&victim->local, stolen);
                break;
            }
            moved++;
        }
        id = as_deque_pop_front(&worker->local);
        as_spin_unlock(&second->queue_lock);
        as_spin_unlock(&first->queue_lock);
        if (moved) {
            worker->steals++;
            worker->stolen += (long long)moved;
            atomic_fetch_add(&as_steals_a, 1);
            atomic_fetch_add(&as_stolen_a, (long long)moved);
        }
        if (id >= 0) {
            atomic_fetch_add(&as_ready_total, -1);
            atomic_fetch_add(&as_inflight_a, 1);
            return id;
        }
    }
    return -1;
}
static int as_any_running_locked(void) {
    for (int i = 0; i < AS_MAX_WORKERS; i++)
        if (atomic_load(&as_workers[i].active) &&
            atomic_load(&as_workers[i].current) >= 0)
            return 1;
    return 0;
}
/* Run one READY task and do post-switch bookkeeping.
   No scheduler lock: the popped task is exclusively ours
   until it parks/yields/finishes, and wake claims are
   CAS-guarded (see as_wake_locked). Returns 0 when the
   task was not claimable. */
static int as_run_one(Nx2Worker *worker, long long id) {
    Nx2Task *task = as_task(id);
    int expect = AS_READY;
    if (!task ||
        !atomic_cas(&task->state, &expect, AS_RUNNING)) {
        atomic_fetch_add(&as_inflight_a, -1);
        return 0;
    }
    if (as_task_ensure_stack(task)) {
        /* Dispatch-time stack OOM (lazy stack): the task
           never starts. Run its cleanup exactly once on
           this scheduler stack (yield inside cleanup is a
           no-op: no task is current), report result 0 and
           done-cancelled, wake joiners. */
        atomic_store(&task->cancel_requested, 1);
        if (task->own && task->cleanup) {
            Nx2AsyncCall cleanup =
                (Nx2AsyncCall)(uintptr_t)task->cleanup;
            cleanup(task->env);
        }
        as_task_finish(task, id);
        as_free_stack(task);
        atomic_fetch_add(&as_inflight_a, -1);
        return 1;
    }
    atomic_store(&task->started, 1);
    atomic_store(&task->queued, 0);
    /* 0.120: single-writer counters (run_gen only after
       the READY->RUNNING CAS win, tasks_run owner-only):
       store-increment drops two locked RMWs per dispatch. */
    long long run_gen = atomic_load(&task->run_gen) + 1;
    atomic_store(&task->run_gen, run_gen);
    atomic_store(&worker->tasks_run,
                 atomic_load(&worker->tasks_run) + 1);
    atomic_store(&worker->preempted_id, -1);
    as_tls_current = id;
    as_tls_task = task;
    as_tls_name_from(task);
    atomic_store(&worker->current, id);
    worker->dispatch_id = id;
    worker->dispatch_gen = run_gen;
    worker->direct_hops = 0;
    if (atomic_load(&as_preempt_on)) {
        long long now = atomic_load(&as_now_ns_cached_a);
        if (!now) now = as_now_ns();
        atomic_store(&worker->quantum_deadline_ns,
                     now + as_quantum_ms * 1000000LL);
    }
    atomic_fetch_add(&as_switches_a, 1);
    as_stack_copy_in(task);
    as_ctx_switch(&worker->sched_ctx, &task->ctx,
                  &task->tsan_fiber);
    atomic_store(&worker->current, -1);
    as_tls_current = -1;
    as_tls_task = NULL;
    /* A direct rendezvous chain may have run several tasks
       since this pick; bookkeeping applies to the task
       that switched back here (dispatch_id/gen), and any
       unsettled direct switcher is settled first so its
       pending wake is enqueued before idle/deadlock
       checks in the worker loop. */
    as_direct_bookkeeping(worker);
    id = worker->dispatch_id;
    run_gen = worker->dispatch_gen;
    task = as_task(id);
    if (!task) {
        atomic_fetch_add(&as_inflight_a, -1);
        return 1;
    }
    /* A parked task may already have been woken and
       re-picked by another worker before this worker
       resumes; only the latest run generation may do
       bookkeeping, otherwise the same stack could be
       pooled twice or the task enqueued while running
       elsewhere. The join spinlock serializes this
       decision against wake claims (as_wake_locked_inner)
       so a pending wake is never orphaned by a stale
       pass: either this pass claims it, or the wake
       claim path enqueues the task itself. Enqueue/free
       happen after unlocking; queued is claimed inside. */
    int enqueue = 0, free_stack = 0, copy_candidate = 0;
    as_join_lock(task);
    if (atomic_load(&task->run_gen) == run_gen) {
        int sw = 2;
        if (atomic_cas(&task->switch_state, &sw, 0)) {
            /* Wake arrived while switching out: claim and
               enqueue it now. */
            int state = AS_PARKED;
            if (atomic_cas(&task->state, &state, AS_READY)) {
                atomic_store(&task->park_reason, AP_NONE);
                atomic_store(&task->deadline_ms, -1);
                atomic_store(&task->queued, 1);
                enqueue = 1;
            }
        } else {
            sw = 1;
            atomic_cas(&task->switch_state, &sw, 0);
            int state = atomic_load(&task->state);
            /* Parked with no wake claimed (sleep/fd parks
               reach bookkeeping here): stack copy-out
               candidate, settled outside the join lock. */
            if (state == AS_PARKED &&
                atomic_load(&task->switch_state) == 0)
                copy_candidate = 1;
            if (atomic_load(&worker->preempted_id) == id &&
                state == AS_RUNNING) {
                atomic_store(&task->state, AS_READY);
                atomic_store(&task->queued, 1);
                worker->preemptions++;
                atomic_fetch_add(&as_preemptions_a, 1);
                enqueue = 1;
            } else if (state == AS_READY &&
                       !atomic_load(&task->queued)) {
                atomic_store(&task->queued, 1);
                enqueue = 1; /* yield */
            } else if (state == AS_DONE) {
                free_stack = 1;
            }
        }
    }
    as_join_unlock(task);
    if (enqueue) as_enqueue(id, 0);
    if (free_stack) as_free_stack(task);
    if (copy_candidate) as_stack_maybe_copy_out(task);
    atomic_fetch_add(&as_inflight_a, -1);
    return 1;
}
static void as_worker_loop(Nx2Worker *worker) {
    as_tsan_fiber_capture(&worker->tsan_fiber);
    as_tls_worker = worker;
    as_tls_current = -1;
    as_tls_task = NULL;
    as_sigurg_mask(0); /* unblocked; PC check guards seam */
    for (;;) {
        /* Fast path: own deque, no scheduler lock. Bounded
           so timers/global work/stealing stay fair: the
           slow path runs at least every 64 local picks,
           and every 8 when a deadline or global work is
           pending. */
        long long stop_task = atomic_load(&as_run_stop_task_a);
        Nx2Task *stop = stop_task >= 0 ? as_task(stop_task)
                                       : NULL;
        if (atomic_load(&worker->local.len) > 0 &&
            !atomic_load(&as_stop_code_a) &&
            atomic_load(&as_live_a) > 0 &&
            !(stop && atomic_load(&stop->state) == AS_DONE)) {
            long long limit = 64;
            if (atomic_load(&as_next_deadline_a) >= 0 ||
                atomic_load(&as_run_deadline_a) >= 0 ||
                atomic_load(&as_global.len) > 0)
                limit = 8;
            /* A due timer can be the reason we were preempted.
               Do not immediately resume the same CPU-bound task
               for another eight quanta before servicing the timer. */
            long long due = atomic_load(&as_next_deadline_a);
            long long stop_at = atomic_load(&as_run_deadline_a);
            if (due >= 0 || stop_at >= 0) {
                long long now = now_ms();
                if ((due >= 0 && due <= now) ||
                    (stop_at >= 0 && stop_at <= now))
                    limit = 0;
            }
            if (worker->local_picks < limit) {
                as_spin_lock(&worker->queue_lock);
                long long id =
                    as_deque_pop_front(&worker->local);
                as_spin_unlock(&worker->queue_lock);
                if (id >= 0) {
                    atomic_fetch_add(&as_ready_total, -1);
                    atomic_fetch_add(&as_inflight_a, 1);
                    worker->local_picks++;
                    as_run_one(worker, id);
                    continue;
                }
            }
        }
        worker->local_picks = 0;
        pthread_mutex_lock(&as_lock);
        if (as_stop_code) {
            pthread_mutex_unlock(&as_lock);
            break;
        }
        if (as_run_stop_task >= 0) {
            Nx2Task *stop = as_task(as_run_stop_task);
            if (!stop ||
                atomic_load(&stop->state) == AS_DONE) {
                as_stop_code = 3;
                atomic_store(&as_stop_code_a, 3);
                as_broadcast_all_locked();
                pthread_mutex_unlock(&as_lock);
                break;
            }
        } else if (atomic_load(&as_live_a) <= 0) {
            as_stop_code = 4;
            atomic_store(&as_stop_code_a, 4);
            as_broadcast_all_locked();
            pthread_mutex_unlock(&as_lock);
            break;
        }
        long long now = now_ms();
        if (as_run_deadline_ms >= 0 &&
            now >= as_run_deadline_ms) {
            as_stop_code = 2;
            atomic_store(&as_stop_code_a, 2);
            as_broadcast_all_locked();
            pthread_mutex_unlock(&as_lock);
            break;
        }
        long long next = atomic_load(&as_next_deadline_a);
        if (next >= 0 && now >= next)
            as_expire_locked(now);
        /* Snapshot BEFORE the pick: an enqueue landing
           between pick and the idle-wait guard below must
           be visible to that guard. Sole-local-wake
           enqueues suppress the idle signal (the enqueuing
           worker runs the task next), so the guard is the
           only thing stopping this worker from cond-waiting
           with the woken task in its own deque (item 28C
           TSan select hang: snapshot was taken after the
           pick, hiding exactly that enqueue). */
        long long ready_snapshot =
            atomic_load(&as_ready_total);
        long long id = as_pick_locked(worker);
        if (id < 0) {
            /* Nobody ready on this worker. */
            if (atomic_load(&as_live_a) > 0 &&
                !as_any_running_locked() &&
                atomic_load(&as_ready_total) <= 0 &&
                atomic_load(&as_inflight_a) <= 0 &&
                atomic_load(&as_next_deadline_a) < 0 &&
                !as_fd_waiters && as_run_deadline_ms < 0) {
                as_stop_code = 1; /* deadlock */
                atomic_store(&as_stop_code_a, 1);
                as_broadcast_all_locked();
                pthread_mutex_unlock(&as_lock);
                break;
            }
            long long wait_ms = -1;
            next = atomic_load(&as_next_deadline_a);
            if (next >= 0) wait_ms = next - now_ms();
            if (as_run_deadline_ms >= 0) {
                long long left =
                    as_run_deadline_ms - now_ms();
                if (wait_ms < 0 || left < wait_ms)
                    wait_ms = left;
            }
            if (as_fd_waiters && as_epoll_fd >= 0 &&
                !as_poller_active) {
                as_poller_active = 1;
                int timeout = wait_ms < 0 ? 50
                    : wait_ms > 50 ? 50 : (int)wait_ms;
                if (timeout < 0) timeout = 0;
                pthread_mutex_unlock(&as_lock);
                struct epoll_event events[64];
                int ready = epoll_wait(as_epoll_fd, events,
                                       64, timeout);
                pthread_mutex_lock(&as_lock);
                as_poller_active = 0;
                if (ready > 0) {
                    long long n = atomic_load(&as_tasks_len);
                    for (int i = 0; i < ready; i++) {
                        int fd = events[i].data.fd;
                        uint32_t got = events[i].events;
                        for (long long t = 0; t < n; t++) {
                            Nx2Task *task = as_task(t);
                            if (!task ||
                                atomic_load(&task->state) !=
                                    AS_PARKED ||
                                atomic_load(&task->park_reason) != AP_FD ||
                                task->park_chan != fd)
                                continue;
                            int want = (int)task->park_addr;
                            int hit = (want & 1) &&
                                (got & (EPOLLIN | EPOLLHUP |
                                        EPOLLERR));
                            hit = hit || ((want & 2) &&
                                (got & (EPOLLOUT | EPOLLHUP |
                                        EPOLLERR)));
                            if (hit) as_wake_locked(t, 0);
                        }
                    }
                }
                as_expire_locked(now_ms());
                as_broadcast_locked();
                pthread_mutex_unlock(&as_lock);
                continue;
            }
            /* Lost-wakeup guard for lock-free enqueues:
               if ready work arrived after the pre-pick
               snapshot, do not wait. */
            worker->idle = 1;
            atomic_fetch_add(&as_idle_count, 1);
            if (atomic_load(&as_ready_total) >
                ready_snapshot) {
                atomic_fetch_add(&as_idle_count, -1);
                worker->idle = 0;
                pthread_mutex_unlock(&as_lock);
                continue;
            }
            if (wait_ms < 0 && !as_fd_waiters) {
                pthread_cond_wait(&as_cond, &as_lock);
            } else {
                long long cap = as_fd_waiters ? 5 : wait_ms;
                if (cap < 0) cap = 0;
                if (wait_ms >= 0 && wait_ms < cap)
                    cap = wait_ms;
                struct timespec ts;
                clock_gettime(CLOCK_MONOTONIC, &ts);
                ts.tv_sec += cap / 1000;
                ts.tv_nsec += (long)(cap % 1000) * 1000000L;
                if (ts.tv_nsec >= 1000000000L) {
                    ts.tv_sec++;
                    ts.tv_nsec -= 1000000000L;
                }
                pthread_cond_timedwait(&as_cond, &as_lock,
                                       &ts);
            }
            atomic_fetch_add(&as_idle_count, -1);
            worker->idle = 0;
            pthread_mutex_unlock(&as_lock);
            continue;
        }
        pthread_mutex_unlock(&as_lock);
        as_run_one(worker, id);
    }
    as_tls_worker = NULL;
}
static void *as_worker_main(void *arg) {
    Nx2Worker *worker = (Nx2Worker *)arg;
    as_worker_loop(worker);
    return NULL;
}
static int as_run_until(long long stop_task,
                        long long deadline_ms) {
    if (as_tls_current >= 0) return -EDEADLK;
    pthread_mutex_lock(&as_lock);
    if (as_running) {
        pthread_mutex_unlock(&as_lock);
        return -EBUSY;
    }
    as_read_env_locked();
    if (!as_cond_ready) {
        pthread_condattr_t attr;
        pthread_condattr_init(&attr);
        pthread_condattr_setclock(&attr, CLOCK_MONOTONIC);
        pthread_cond_init(&as_cond, &attr);
        pthread_condattr_destroy(&attr);
        as_cond_ready = 1;
    }
    int workers = as_workers_config;
    as_running = 1;
    atomic_store(&as_running_a, 1);
    as_stop_code = 0;
    atomic_store(&as_stop_code_a, 0);
    as_run_stop_task = stop_task;
    atomic_store(&as_run_stop_task_a, stop_task);
    as_run_deadline_ms = deadline_ms;
    atomic_store(&as_run_deadline_a, deadline_ms);
    as_expire_locked(now_ms());
    for (int i = 0; i < workers; i++) {
        as_workers[i].index = i;
        as_workers[i].local_picks = 0;
        atomic_store(&as_workers[i].active, 1);
        as_workers[i].idle = 0;
        atomic_store(&as_workers[i].preempted_id, -1);
        atomic_store(&as_workers[i].current, -1);
        as_workers[i].direct_from = -1;
        as_workers[i].dispatch_id = -1;
        as_workers[i].dispatch_gen = 0;
        as_workers[i].direct_hops = 0;
    }
    as_workers[0].thread = pthread_self();
    pthread_mutex_unlock(&as_lock);
    if (atomic_load(&as_preempt_on) &&
        as_load_ranges() > 0 && as_install_handler() > 0)
        as_ensure_timer();
    int spawned = 0;
    for (int i = 1; i < workers; i++) {
        if (pthread_create(&as_workers[i].thread, NULL,
                           as_worker_main, &as_workers[i]))
            break;
        spawned++;
    }
    if (spawned < workers - 1) {
        pthread_mutex_lock(&as_lock);
        for (int i = spawned + 1; i < workers; i++)
            atomic_store(&as_workers[i].active, 0);
        as_broadcast_locked();
        pthread_mutex_unlock(&as_lock);
    }
    as_worker_loop(&as_workers[0]);
    for (int i = 1; i <= spawned; i++)
        pthread_join(as_workers[i].thread, NULL);
    pthread_mutex_lock(&as_lock);
    int code = as_stop_code;
    for (int i = 0; i < workers; i++)
        atomic_store(&as_workers[i].active, 0);
    as_running = 0;
    atomic_store(&as_running_a, 0);
    pthread_mutex_unlock(&as_lock);
    if (code == 1) return 1;
    if (code == 2) return 2;
    return 0;
}
int nx2_async_run(void) { return as_run_until(-1, -1); }
int nx2_async_yield(void) {
    Nx2Task *task = as_tls_task;
    if (!task) return -1;
    as_direct_bookkeeping(as_tls_worker);
    atomic_store(&task->state, AS_READY);
    atomic_store(&task->switch_state, 1);
    atomic_fetch_add(&as_switches_a, 1);
    as_ctx_switch(&task->ctx, &as_tls_worker->sched_ctx,
                  &as_tls_worker->tsan_fiber);
    as_direct_bookkeeping(as_tls_worker);
    return atomic_load(&task->cancel_requested) ? 1 : 0;
}
int nx2_async_sleep_ms(long long ms) {
    Nx2Task *task = as_tls_task;
    if (!task) {
        if (ms > 0) {
            struct timespec ts;
            ts.tv_sec = ms / 1000;
            ts.tv_nsec = (long)(ms % 1000) * 1000000L;
            nanosleep(&ts, NULL);
        }
        return 0;
    }
    if (atomic_load(&task->cancel_requested)) return 1;
    if (ms <= 0) return nx2_async_yield();
    pthread_mutex_lock(&as_lock);
    if (atomic_load(&task->cancel_requested)) {
        pthread_mutex_unlock(&as_lock);
        return 1;
    }
    atomic_store(&task->park_reason, AP_SLEEP);
    task->park_chan = -1;
    atomic_store(&task->deadline_ms, now_ms() + ms);
    int rc = as_park_locked();
    pthread_mutex_unlock(&as_lock);
    return rc;
}
int nx2_async_cancelled(void) {
    Nx2Task *task = as_tls_task;
    if (!task) return 0;
    return atomic_load(&task->cancel_requested) ? 1 : 0;
}
int nx2_async_cancel(long long id) {
    Nx2Task *task = as_task(id);
    if (!task) return -EBADF;
    as_join_lock(task);
    int done = atomic_load(&task->state) == AS_DONE;
    if (!done) atomic_store(&task->cancel_requested, 1);
    as_join_unlock(task);
    if (!done && atomic_load(&task->state) == AS_PARKED) {
        int need_signal = 0;
        as_wake_deferred(id, 1, &need_signal);
        as_enqueue_signal(0, need_signal);
    }
    return 0;
}
int nx2_async_task_state(long long id) {
    Nx2Task *task = as_task(id);
    if (!task) return -EBADF;
    int state = atomic_load(&task->state);
    if (state == AS_DONE && task->finished_cancelled)
        return 4;
    return state;
}
long long nx2_async_result(long long id) {
    Nx2Task *task = as_task(id);
    return task ? task->result : 0;
}
int nx2_async_join(long long id, long long timeout_ms) {
    Nx2Task *target = as_task(id);
    if (!target) return -EBADF;
    if (atomic_load(&target->state) == AS_DONE) return 0;
    if (id == as_tls_current) return -EDEADLK;
    if (as_tls_current < 0) {
        long long deadline =
            timeout_ms < 0 ? -1 : now_ms() + timeout_ms;
        int rc = as_run_until(id, deadline);
        target = as_task(id);
        int done = target &&
            atomic_load(&target->state) == AS_DONE;
        if (done) return 0;
        return rc == 1 ? 5 : rc;
    }
    Nx2Task *self = as_tls_task;
    if (atomic_load(&self->cancel_requested)) return 1;
    /* Register under the target's join lock only and park
       direct: park fields/state are published before the
       joiner is visible to completion, so the finisher's
       wake claim (pending or enqueue) cannot be lost, and
       the finisher direct-switches back to this joiner.
       A cancel racing registration is claimed by the park
       switch itself. */
    long long deadline =
        timeout_ms < 0 ? -1 : now_ms() + timeout_ms;
    self->park_since_ms = as_now_ms_cached();
    self->park_depth = 0;
    self->park_since_ns = 0;
    atomic_store(&self->park_reason, AP_JOIN);
    self->park_chan = id;
    atomic_store(&self->deadline_ms, deadline);
    long long seq = atomic_load(&self->park_seq) + 1;
    atomic_store(&self->park_seq, seq);
    atomic_store(&self->switch_state, 1);
    atomic_store(&self->state, AS_PARKED);
    as_publish_deadline(deadline);
    target = as_task(id);
    as_join_lock(target);
    if (atomic_load(&target->state) == AS_DONE) {
        as_join_unlock(target);
        atomic_store(&self->state, AS_RUNNING);
        atomic_store(&self->switch_state, 0);
        atomic_store(&self->park_reason, AP_NONE);
        atomic_store(&self->deadline_ms, -1);
        return 0;
    }
    if (as_grow_int((void **)&target->joiners,
                    &target->joiners_cap,
                    target->joiners_len + 1,
                    sizeof(Nx2Waiter))) {
        as_join_unlock(target);
        atomic_store(&self->state, AS_RUNNING);
        atomic_store(&self->switch_state, 0);
        atomic_store(&self->park_reason, AP_NONE);
        atomic_store(&self->deadline_ms, -1);
        return -ENOMEM;
    }
    target->joiners[target->joiners_len].task =
        as_tls_current;
    target->joiners[target->joiners_len].seq = seq;
    target->joiners_len++;
    as_join_unlock(target);
    int rc = as_park_direct_switch(self, AP_JOIN);
    target = as_task(id);
    int done = target &&
        atomic_load(&target->state) == AS_DONE;
    return done ? 0 : rc;
}
int nx2_async_await_fd(int fd, int events, long long timeout_ms) {
    if (fd < 0) return -EBADF;
    if (!as_tls_task) {
        struct pollfd pfd;
        pfd.fd = fd;
        pfd.events = (short)((events & 1 ? POLLIN : 0) |
                             (events & 2 ? POLLOUT : 0));
        pfd.revents = 0;
        int timeout = timeout_ms < 0 ? -1
            : timeout_ms > 3600000 ? 3600000
                                   : (int)timeout_ms;
        int rc = poll(&pfd, 1, timeout);
        if (rc < 0) return nx2_neg_errno();
        return rc == 0 ? 2 : 0;
    }
    pthread_mutex_lock(&as_lock);
    Nx2Task *task = as_tls_task;
    if (atomic_load(&task->cancel_requested)) {
        pthread_mutex_unlock(&as_lock);
        return 1;
    }
    if (as_epoll_fd < 0) {
        as_epoll_fd = epoll_create1(EPOLL_CLOEXEC);
        if (as_epoll_fd < 0) {
            int rc = nx2_neg_errno();
            pthread_mutex_unlock(&as_lock);
            return rc;
        }
    }
    struct epoll_event event;
    memset(&event, 0, sizeof event);
    event.events = EPOLLIN | EPOLLOUT;
    event.data.fd = fd;
    if (epoll_ctl(as_epoll_fd, EPOLL_CTL_ADD, fd, &event)) {
        if (errno == EEXIST)
            epoll_ctl(as_epoll_fd, EPOLL_CTL_MOD, fd, &event);
        else {
            int rc = nx2_neg_errno();
            pthread_mutex_unlock(&as_lock);
            return rc;
        }
    }
    atomic_store(&task->park_reason, AP_FD);
    task->park_chan = fd;
    task->park_addr = events;
    atomic_store(&task->deadline_ms,
        timeout_ms < 0 ? -1 : now_ms() + timeout_ms);
    int rc = as_park_locked();
    pthread_mutex_unlock(&as_lock);
    return rc;
}
#endif /* __linux__ */
