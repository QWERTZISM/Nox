/* SPDX-License-Identifier: MIT */
/* nx_host.c fragment (0.122 structure-cap split of
   posix_async_core.inc, behavior-identical): task
   completion/entry and the public nx2_async_* surface,
   included immediately after posix_async_core.inc and
   before posix_async_spawn.inc, preserving original
   source order. See posix_async_core.inc header for the
   scheduler contract. */
#if defined(__linux__)
/* Completion bookkeeping shared by as_task_entry and the
   dispatch-time stack-OOM path in as_run_one (which is
   already on the scheduler stack and must not switch). */
static void as_task_finish(Nx2Task *task, long long id) {
    as_join_lock(task);
    task->finished_cancelled =
        atomic_load(&task->cancel_requested);
    atomic_store(&task->state, AS_DONE);
    Nx2Waiter *joiners = task->joiners;
    int joiners_len = task->joiners_len;
    task->joiners_len = 0;
    as_join_unlock(task);
    long long live = atomic_fetch_add(&as_live_a, -1) - 1;
    /* Wake joiners under their join locks only (no
       as_lock): a joiner enqueued on this worker is the
       completion direct-switch target. */
    int need_signal = 0;
    for (int i = 0; i < joiners_len; i++) {
        /* Validate seq/reason/target: a joiner that timed
           out or was cancelled stays listed until now and
           must not be woken out of a later park. */
        Nx2Task *joiner = as_task(joiners[i].task);
        if (!joiner ||
            atomic_load(&joiner->state) != AS_PARKED ||
            atomic_load(&joiner->park_seq) !=
                joiners[i].seq ||
            atomic_load(&joiner->park_reason) != AP_JOIN ||
            joiner->park_chan != id)
            continue;
        int signal = 0;
        as_wake_deferred(joiners[i].task, 0, &signal);
        need_signal |= signal;
    }
    as_enqueue_signal(0, need_signal);
    if (live <= 0 || atomic_load(&as_ready_total) <= 0)
        as_wake_idle();
}
static void as_task_entry(void) {
    Nx2Task *task = as_tls_task;
    if (!atomic_load(&task->cancel_requested)) {
        if (task->has_result) {
            Nx2AsyncCallResult call =
                (Nx2AsyncCallResult)(uintptr_t)task->call;
            task->result = call(task->env);
        } else {
            Nx2AsyncCall call =
                (Nx2AsyncCall)(uintptr_t)task->call;
            call(task->env);
        }
        task = as_tls_task;
    }
    if (task->own && task->cleanup) {
        Nx2AsyncCall cleanup =
            (Nx2AsyncCall)(uintptr_t)task->cleanup;
        cleanup(task->env);
        task = as_tls_task;
    }
    as_task_finish(task, as_tls_current);
    as_task_complete_switch(task);
    abort(); /* a finished task is never resumed */
}

int nx2_async_supported(void) { return 1; }
long long nx2_async_now_ms(void) { return now_ms(); }
long long nx2_async_current(void) { return as_tls_current; }
long long nx2_panic_task_id(void) { return as_tls_current; }
const char *nx2_panic_task_name(void) {
    return as_tls_current >= 0 ? as_tls_task_name : NULL;
}
int nx2_async_set_name(long long id, const char *name) {
    if (!name) return -EINVAL;
    Nx2Task *task = as_task(id);
    if (!task) return -EBADF;
    as_join_lock(task);
    Nx2TaskCold *cold = as_task_cold(task, 1);
    if (!cold) {
        as_join_unlock(task);
        return -ENOMEM;
    }
    snprintf(cold->name, sizeof cold->name, "%s", name);
    atomic_store(&task->name_len,
                 (int)strlen(cold->name));
    as_join_unlock(task);
    return 0;
}
long long nx2_async_live_tasks(void) {
    return atomic_load(&as_live_a);
}
long long nx2_async_switches(void) {
    return atomic_load(&as_switches_a);
}
long long nx2_async_stack_bytes(void) {
    long long total = 0;
    long long n = atomic_load(&as_tasks_len);
    for (long long i = 0; i < n; i++) {
        Nx2Task *task = as_task(i);
        if (task && task->stack_base &&
            atomic_load(&task->state) != AS_DONE)
            total += task->stack_bytes;
    }
    return total;
}
int nx2_async_runtime_create(void) {
    pthread_mutex_lock(&as_lock);
    int serial = (int)++as_runtime_serial;
    pthread_mutex_unlock(&as_lock);
    return serial;
}
/* Owner identity for std/sync.nx (task id, else thread). */
long long nx2_async_owner_id(void) {
    if (as_tls_current >= 0) return -(as_tls_current + 2);
    return nx2_thread_ident();
}
/* Called by the seam lock slots on acquire/release. */
void nx2_async_lock_pin(int delta) {
    if (as_tls_task) as_tls_task->lock_pins += delta;
}
int nx2_async_set_workers(long long n) {
    if (n < 1 || n > AS_MAX_WORKERS) return -EINVAL;
    pthread_mutex_lock(&as_lock);
    if (as_running) {
        pthread_mutex_unlock(&as_lock);
        return -EBUSY;
    }
    as_workers_config = (int)n;
    as_workers_explicit = 1;
    pthread_mutex_unlock(&as_lock);
    return 0;
}
long long nx2_async_workers(void) {
    pthread_mutex_lock(&as_lock);
    as_read_env_locked();
    long long n = as_workers_config;
    pthread_mutex_unlock(&as_lock);
    return n;
}
int nx2_async_set_preemption(long long on, long long quantum_ms) {
    if (quantum_ms < 1 || quantum_ms > 1000) return -EINVAL;
    pthread_mutex_lock(&as_lock);
    as_preempt_explicit = 1;
    as_quantum_ms = quantum_ms;
    if (!on) {
        atomic_store(&as_preempt_on, 0);
        pthread_mutex_unlock(&as_lock);
        return 0;
    }
    if (as_load_ranges() < 0 || as_install_handler() < 0) {
        atomic_store(&as_preempt_on, 0);
        pthread_mutex_unlock(&as_lock);
        return -ENOSYS;
    }
    atomic_store(&as_preempt_on, 1);
    pthread_mutex_unlock(&as_lock);
    as_ensure_timer();
    return 0;
}
int nx2_async_preemption_enabled(void) {
    pthread_mutex_lock(&as_lock);
    as_read_env_locked();
    int on = atomic_load(&as_preempt_on) &&
             as_load_ranges() > 0 &&
             as_install_handler() > 0;
    pthread_mutex_unlock(&as_lock);
    return on ? 1 : 0;
}
/* Parked-stack copying on/off (0.122, default on above
   the live-task threshold; NX_ASYNC_STACK_COPY=0 also
   disables). Turning it off does not copy back tasks
   already copied out; they restore on dispatch. */
int nx2_async_set_stack_copy(long long on) {
    pthread_mutex_lock(&as_lock);
    as_stack_copy_explicit = 1;
    atomic_store(&as_stack_copy_on, on != 0);
    pthread_mutex_unlock(&as_lock);
    return 0;
}
long long nx2_async_stat(long long kind) {
    switch (kind) {
    case 0: return atomic_load(&as_steals_a);
    case 1: return atomic_load(&as_stolen_a);
    case 2: return atomic_load(&as_preemptions_a);
    case 3: return atomic_load(&as_ready_total);
    case 4: return (long long)atomic_load(&as_global.len);
    case 5: return as_quantum_ms;
    case 6: return atomic_load(&as_direct_handoffs_a);
    case 7: return atomic_load(&as_stack_copyouts_a);
    case 8: return atomic_load(&as_stack_copied_now_a);
    case 9: return atomic_load(&as_stack_copy_bytes_a);
    default: return -EINVAL;
    }
}
long long nx2_async_worker_tasks(long long index) {
    if (index < 0 || index >= AS_MAX_WORKERS) return -EINVAL;
    return atomic_load(&as_workers[index].tasks_run);
}

#endif /* __linux__ */
