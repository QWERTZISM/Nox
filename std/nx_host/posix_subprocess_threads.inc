/* SPDX-License-Identifier: MIT */
/* nx_host.c fragment (0.85 split): posix_subprocess_threads. Included by
   std/nx_host.c inside the POSIX branch, original order. */
/* ---- subprocess (argv array, never a shell) ---- */
enum { PROC_MAX = 64, PROC_ARGS_MAX = 256, PROC_ENV_MAX = 128 };
static _Thread_local char *proc_argv[PROC_ARGS_MAX + 1];
static _Thread_local int proc_argc;
static _Thread_local char *proc_env[PROC_ENV_MAX];
static _Thread_local int proc_envc;
static _Thread_local char proc_cwd[PATH_MAX];
typedef struct {
    pid_t pid;
    int status;      /* wait status, valid when done */
    int done;
    unsigned char *out, *err;
    size_t out_len, out_cap, err_len, err_cap;
    pthread_t out_thread, err_thread, in_thread;
    int has_out_thread, has_err_thread, has_in_thread;
    int out_fd, err_fd, in_fd;
    unsigned char *stdin_data;
    size_t stdin_len;
    pthread_mutex_t lock;
} Proc;
static Proc *procs[PROC_MAX];
static pthread_mutex_t proc_table_lock = PTHREAD_MUTEX_INITIALIZER;
int nx2_proc_clear(void) {
    while (proc_argc) free(proc_argv[--proc_argc]);
    proc_argv[0] = NULL;
    while (proc_envc) free(proc_env[--proc_envc]);
    proc_cwd[0] = 0;
    return 0;
}
int nx2_proc_arg(const char *text) {
    if (proc_argc >= PROC_ARGS_MAX) return -ENOSPC;
    char *copy = strdup(text);
    if (!copy) return -ENOMEM;
    proc_argv[proc_argc] = copy;
    proc_argv[++proc_argc] = NULL;
    return proc_argc;
}
int nx2_proc_env(const char *name, const char *value) {
    if (proc_envc >= PROC_ENV_MAX) return -ENOSPC;
    size_t n = strlen(name) + strlen(value) + 2;
    char *entry = malloc(n);
    if (!entry) return -ENOMEM;
    snprintf(entry, n, "%s=%s", name, value);
    proc_env[proc_envc++] = entry;
    return proc_envc;
}
int nx2_proc_cwd(const char *path) {
    if (strlen(path) >= sizeof(proc_cwd)) return -ENAMETOOLONG;
    strcpy(proc_cwd, path);
    return 0;
}
typedef struct { Proc *proc; int fd; int is_err; } DrainArg;
static void *drain_main(void *arg) {
    DrainArg *drain = arg;
    unsigned char chunk[16384];
    for (;;) {
        ssize_t n = read(drain->fd, chunk, sizeof(chunk));
        if (n < 0 && errno == EINTR) continue;
        if (n <= 0) break;
        pthread_mutex_lock(&drain->proc->lock);
        if (drain->is_err)
            buf_append(&drain->proc->err, &drain->proc->err_len,
                       &drain->proc->err_cap, chunk, (size_t)n);
        else
            buf_append(&drain->proc->out, &drain->proc->out_len,
                       &drain->proc->out_cap, chunk, (size_t)n);
        pthread_mutex_unlock(&drain->proc->lock);
    }
    close(drain->fd);
    free(drain);
    return NULL;
}
/* Static TLS is part of the pthread allocation on glibc. A fixed
   128 KiB stack fails for larger generated programs, silently losing IO.
   Keep the default size. No thread is created for an empty stdin. */
static int proc_thread_create(pthread_t *thread,
                              void *(*main_fn)(void *),
                              void *arg) {
    return pthread_create(thread, NULL, main_fn, arg);
}
static void *stdin_main(void *arg) {
    Proc *proc = arg;
    size_t done = 0;
    while (done < proc->stdin_len) {
        ssize_t n = write(proc->in_fd, proc->stdin_data + done,
                          proc->stdin_len - done);
        if (n < 0 && errno == EINTR) continue;
        if (n <= 0) break;
        done += (size_t)n;
    }
    close(proc->in_fd);
    return NULL;
}
static int make_pipe(int fds[2]) {
    if (pipe(fds)) return nx2_neg_errno();
    for (int i = 0; i < 2; i++) {
        int flags = fcntl(fds[i], F_GETFD);
        if (flags >= 0) fcntl(fds[i], F_SETFD, flags | FD_CLOEXEC);
    }
    return 0;
}
static void proc_destroy(Proc *proc);
int nx2_proc_start(int capture_out, int capture_err) {
    if (!proc_argc) return -EINVAL;
    ignore_sigpipe();
    Proc *proc = calloc(1, sizeof(Proc));
    if (!proc) return -ENOMEM;
    pthread_mutex_init(&proc->lock, NULL);
    proc->out_fd = proc->err_fd = proc->in_fd = -1;
    if (stage_len) {
        proc->stdin_data = malloc(stage_len);
        if (!proc->stdin_data) { free(proc); return -ENOMEM; }
        memcpy(proc->stdin_data, stage_buf, stage_len);
        proc->stdin_len = stage_len;
    }
    int in_pipe[2] = {-1, -1}, out_pipe[2] = {-1, -1}, err_pipe[2] = {-1, -1};
    int exec_pipe[2] = {-1, -1};
    if (make_pipe(in_pipe) || make_pipe(exec_pipe) ||
        (capture_out && make_pipe(out_pipe)) ||
        (capture_err && make_pipe(err_pipe))) {
        int saved = errno;
        free(proc->stdin_data);
        free(proc);
        return -saved;
    }
    /* Child environment: environ with overrides applied. */
    int env_count = 0;
    while (environ[env_count]) env_count++;
    char **envp = calloc((size_t)env_count + proc_envc + 1, sizeof(char *));
    if (!envp) { free(proc->stdin_data); free(proc); return -ENOMEM; }
    int env_used = 0;
    for (int i = 0; i < env_count; i++) {
        int overridden = 0;
        for (int j = 0; j < proc_envc; j++) {
            size_t name_len = strcspn(proc_env[j], "=");
            if (!strncmp(environ[i], proc_env[j], name_len) &&
                environ[i][name_len] == '=')
                overridden = 1;
        }
        if (!overridden) envp[env_used++] = environ[i];
    }
    for (int j = 0; j < proc_envc; j++) envp[env_used++] = proc_env[j];
    envp[env_used] = NULL;
    fflush(NULL);
    pid_t pid = fork();
    if (pid == 0) {
        setpgid(0, 0);
        if (dup2(in_pipe[0], STDIN_FILENO) < 0) _exit(126);
        if (capture_out && dup2(out_pipe[1], STDOUT_FILENO) < 0) _exit(126);
        if (capture_err && dup2(err_pipe[1], STDERR_FILENO) < 0) _exit(126);
        if (proc_cwd[0] && chdir(proc_cwd)) {
            int saved = errno;
            ssize_t ignored = write(exec_pipe[1], &saved, sizeof(saved));
            (void)ignored;
            _exit(126);
        }
        execve(proc_argv[0], proc_argv, envp);
        if (errno == ENOENT && !strchr(proc_argv[0], '/')) {
            /* PATH search like Python/execvp, still no shell. */
            const char *path = getenv("PATH");
            if (!path) path = "/usr/bin:/bin";
            char candidate[PATH_MAX];
            const char *cursor = path;
            while (*cursor) {
                const char *colon = strchr(cursor, ':');
                size_t dir_len = colon ? (size_t)(colon - cursor) : strlen(cursor);
                if (dir_len + strlen(proc_argv[0]) + 2 < sizeof(candidate)) {
                    memcpy(candidate, cursor, dir_len);
                    candidate[dir_len] = '/';
                    strcpy(candidate + dir_len + 1, proc_argv[0]);
                    execve(candidate, proc_argv, envp);
                    if (errno != ENOENT && errno != ENOTDIR) break;
                }
                if (!colon) break;
                cursor = colon + 1;
            }
        }
        int saved = errno;
        ssize_t ignored = write(exec_pipe[1], &saved, sizeof(saved));
        (void)ignored;
        _exit(127);
    }
    free(envp);
    close(in_pipe[0]);
    close(exec_pipe[1]);
    if (capture_out) close(out_pipe[1]);
    if (capture_err) close(err_pipe[1]);
    if (pid < 0) {
        int saved = errno;
        close(in_pipe[1]);
        close(exec_pipe[0]);
        if (capture_out) close(out_pipe[0]);
        if (capture_err) close(err_pipe[0]);
        free(proc->stdin_data);
        free(proc);
        return -saved;
    }
    /* Exec handshake: EOF means exec succeeded (CLOEXEC). */
    int child_errno = 0;
    ssize_t got = 0;
    char *dst = (char *)&child_errno;
    while (got < (ssize_t)sizeof(child_errno)) {
        ssize_t n = read(exec_pipe[0], dst + got,
                         sizeof(child_errno) - (size_t)got);
        if (n < 0 && errno == EINTR) continue;
        if (n <= 0) break;
        got += n;
    }
    close(exec_pipe[0]);
    if (got == (ssize_t)sizeof(child_errno) && child_errno) {
        int status;
        while (waitpid(pid, &status, 0) < 0 && errno == EINTR) {}
        close(in_pipe[1]);
        if (capture_out) close(out_pipe[0]);
        if (capture_err) close(err_pipe[0]);
        free(proc->stdin_data);
        free(proc);
        return -child_errno;
    }
    proc->pid = pid;
    proc->in_fd = in_pipe[1];
    if (capture_out) {
        DrainArg *drain = malloc(sizeof(DrainArg));
        if (drain) {
            drain->proc = proc; drain->fd = out_pipe[0]; drain->is_err = 0;
            proc->has_out_thread = !proc_thread_create(
                &proc->out_thread, drain_main, drain);
        }
        if (!proc->has_out_thread) { close(out_pipe[0]); free(drain); }
    }
    if (capture_err) {
        DrainArg *drain = malloc(sizeof(DrainArg));
        if (drain) {
            drain->proc = proc; drain->fd = err_pipe[0]; drain->is_err = 1;
            proc->has_err_thread = !proc_thread_create(
                &proc->err_thread, drain_main, drain);
        }
        if (!proc->has_err_thread) { close(err_pipe[0]); free(drain); }
    }
    if (proc->stdin_len > 0) {
        proc->has_in_thread = !proc_thread_create(
            &proc->in_thread, stdin_main, proc);
        if (!proc->has_in_thread) close(in_pipe[1]);
    } else {
        /* No stdin payload: close the pipe here instead of
           spawning a thread whose only job was closing it
           (the web supervisor spawns every worker this
           way). Child stdin still sees EOF. */
        close(in_pipe[1]);
        proc->in_fd = -1;
        proc->has_in_thread = 0;
    }
    if ((capture_out && !proc->has_out_thread) ||
        (capture_err && !proc->has_err_thread) ||
        (proc->stdin_len && !proc->has_in_thread)) {
        proc_destroy(proc);
        return -EAGAIN;
    }
    pthread_mutex_lock(&proc_table_lock);
    int id = -1;
    for (int i = 0; i < PROC_MAX; i++)
        if (!procs[i]) { id = i; break; }
    if (id >= 0) procs[id] = proc;
    pthread_mutex_unlock(&proc_table_lock);
    if (id < 0) {
        proc_destroy(proc);
        return -ENOSPC;
    }
    return id;
}
static Proc *proc_at(int id) {
    return id >= 0 && id < PROC_MAX ? procs[id] : NULL;
}
int nx2_proc_poll(int id) {
    Proc *proc = proc_at(id);
    if (!proc) return -EBADF;
    if (proc->done) return 1;
    int status;
    pid_t r;
    do { r = waitpid(proc->pid, &status, WNOHANG); }
    while (r < 0 && errno == EINTR);
    if (r == proc->pid) { proc->done = 1; proc->status = status; return 1; }
    if (r < 0) return nx2_neg_errno();
    return 0;
}
int nx2_proc_status(int id) {
    Proc *proc = proc_at(id);
    if (!proc) return -EBADF;
    if (!proc->done) return -1000;
    if (WIFEXITED(proc->status)) return WEXITSTATUS(proc->status);
    if (WIFSIGNALED(proc->status)) return 128 + WTERMSIG(proc->status);
    return -1001;
}
long long nx2_proc_pid(int id) {
    Proc *proc = proc_at(id);
    return proc ? (long long)proc->pid : -EBADF;
}
int nx2_proc_wait(int id, long long timeout_ms) {
    Proc *proc = proc_at(id);
    if (!proc) return -EBADF;
    long long deadline = timeout_ms < 0 ? -1 : now_ms() + timeout_ms;
    for (;;) {
        int r = nx2_proc_poll(id);
        if (r == 1) {
            /* Drainers finish at pipe EOF; join so captured
               output is complete before stdout/stderr reads. */
            if (proc->has_out_thread) {
                pthread_join(proc->out_thread, NULL);
                proc->has_out_thread = 0;
            }
            if (proc->has_err_thread) {
                pthread_join(proc->err_thread, NULL);
                proc->has_err_thread = 0;
            }
            if (proc->has_in_thread) {
                pthread_join(proc->in_thread, NULL);
                proc->has_in_thread = 0;
            }
            return 0;
        }
        if (r < 0) return r;
        if (deadline >= 0 && now_ms() >= deadline) return -ETIMEDOUT;
        struct timespec pause_ts = {0, 1000000};
        nanosleep(&pause_ts, NULL);
    }
}
int nx2_proc_kill(int id, int sig) {
    Proc *proc = proc_at(id);
    if (!proc) return -EBADF;
    if (proc->done) return 0;
    if (kill(-proc->pid, sig) && kill(proc->pid, sig)) return nx2_neg_errno();
    return 0;
}
int nx2_proc_stdout(int id) {
    Proc *proc = proc_at(id);
    if (!proc) return -EBADF;
    pthread_mutex_lock(&proc->lock);
    int r = set_out(proc->out, proc->out_len);
    pthread_mutex_unlock(&proc->lock);
    return r;
}
int nx2_proc_stderr(int id) {
    Proc *proc = proc_at(id);
    if (!proc) return -EBADF;
    pthread_mutex_lock(&proc->lock);
    int r = buf_set(&err_buf, &err_len, &err_cap, proc->err, proc->err_len)
                ? -ENOMEM : (int)proc->err_len;
    pthread_mutex_unlock(&proc->lock);
    return r;
}
static void proc_destroy(Proc *proc) {
    if (!proc->done) {
        kill(-proc->pid, SIGKILL);
        int status;
        while (waitpid(proc->pid, &status, 0) < 0 && errno == EINTR) {}
    }
    if (proc->has_in_thread) pthread_join(proc->in_thread, NULL);
    if (proc->has_out_thread) pthread_join(proc->out_thread, NULL);
    if (proc->has_err_thread) pthread_join(proc->err_thread, NULL);
    pthread_mutex_destroy(&proc->lock);
    free(proc->out);
    free(proc->err);
    free(proc->stdin_data);
    free(proc);
}
int nx2_proc_free(int id) {
    pthread_mutex_lock(&proc_table_lock);
    Proc *proc = proc_at(id);
    if (proc) procs[id] = NULL;
    pthread_mutex_unlock(&proc_table_lock);
    if (!proc) return -EBADF;
    proc_destroy(proc);
    return 0;
}

/* ---- threading primitives ---- */
typedef void (*Nx2Target)(long long);
enum { THREAD_MAX = 256, SYNC_MAX = 256 };
typedef struct {
    pthread_t thread;
    Nx2Target target;
    long long index;
    volatile int done;
    int used;
    int joining; /* one joiner claims pthread_join */
    /* Closure job (0.92): call(env) -> result, cleanup(env)
       exactly once when own; target NULL selects this form. */
    long long call, cleanup, env, result;
    int own, has_result;
} ThreadSlot;
static ThreadSlot thread_slots[THREAD_MAX];
static pthread_mutex_t thread_table_lock = PTHREAD_MUTEX_INITIALIZER;
static volatile int thread_active_count;
static void *thread_main(void *arg) {
    ThreadSlot *slot = arg;
    if (slot->target) {
        slot->target(slot->index);
    } else {
        typedef long long (*Nx2ClosureCall)(long long);
        typedef void (*Nx2ClosureCleanup)(long long);
        Nx2ClosureCall call =
            (Nx2ClosureCall)(uintptr_t)slot->call;
        if (slot->has_result) slot->result = call(slot->env);
        else (void)call(slot->env);
        if (slot->own && slot->cleanup) {
            Nx2ClosureCleanup cleanup =
                (Nx2ClosureCleanup)(uintptr_t)slot->cleanup;
            cleanup(slot->env);
        }
    }
    __atomic_store_n(&slot->done, 1, __ATOMIC_SEQ_CST);
    __atomic_sub_fetch(&thread_active_count, 1, __ATOMIC_SEQ_CST);
    return NULL;
}
int nx2_thread_start(Nx2Target target, long long index) {
    pthread_mutex_lock(&thread_table_lock);
    int id = -1;
    for (int i = 0; i < THREAD_MAX; i++)
        if (!thread_slots[i].used) { id = i; break; }
    if (id >= 0) {
        thread_slots[id].used = 1;
        thread_slots[id].joining = 0;
        thread_slots[id].done = 0;
        thread_slots[id].target = target;
        thread_slots[id].index = index;
        thread_slots[id].call = 0;
        thread_slots[id].result = 0;
    }
    pthread_mutex_unlock(&thread_table_lock);
    if (id < 0) return -ENOSPC;
    __atomic_add_fetch(&thread_active_count, 1, __ATOMIC_SEQ_CST);
    int rc = pthread_create(&thread_slots[id].thread, NULL, thread_main,
                            &thread_slots[id]);
    if (rc) {
        __atomic_sub_fetch(&thread_active_count, 1, __ATOMIC_SEQ_CST);
        pthread_mutex_lock(&thread_table_lock);
        thread_slots[id].used = 0;
        pthread_mutex_unlock(&thread_table_lock);
        return -rc;
    }
    nxprof_thread_note();
    return id;
}
/* Closure-on-thread (0.92, errgroup/thread jobs): the closure
   fat record decomposed by std/thread_job.nx. call(env) runs on
   a new OS thread; cleanup(env) runs exactly once after it
   when own is set (also on create failure, so the environment
   never leaks). Result readable via nx2_thread_result before
   join frees the slot. */
int nx2_thread_start_closure(long long call, long long cleanup,
                             long long env, long long own,
                             long long has_result) {
    if (!call) return -EINVAL;
    pthread_mutex_lock(&thread_table_lock);
    int id = -1;
    for (int i = 0; i < THREAD_MAX; i++)
        if (!thread_slots[i].used) { id = i; break; }
    if (id >= 0) {
        thread_slots[id].used = 1;
        thread_slots[id].joining = 0;
        thread_slots[id].done = 0;
        thread_slots[id].target = NULL;
        thread_slots[id].index = 0;
        thread_slots[id].call = call;
        thread_slots[id].cleanup = cleanup;
        thread_slots[id].env = env;
        thread_slots[id].own = own != 0;
        thread_slots[id].has_result = has_result != 0;
        thread_slots[id].result = 0;
    }
    pthread_mutex_unlock(&thread_table_lock);
    if (id < 0) {
        if (own && cleanup) {
            typedef void (*Nx2ClosureCleanup)(long long);
            ((Nx2ClosureCleanup)(uintptr_t)cleanup)(env);
        }
        return -ENOSPC;
    }
    __atomic_add_fetch(&thread_active_count, 1, __ATOMIC_SEQ_CST);
    int rc = pthread_create(&thread_slots[id].thread, NULL,
                            thread_main, &thread_slots[id]);
    if (rc) {
        __atomic_sub_fetch(&thread_active_count, 1,
                           __ATOMIC_SEQ_CST);
        pthread_mutex_lock(&thread_table_lock);
        thread_slots[id].used = 0;
        pthread_mutex_unlock(&thread_table_lock);
        if (own && cleanup) {
            typedef void (*Nx2ClosureCleanup)(long long);
            ((Nx2ClosureCleanup)(uintptr_t)cleanup)(env);
        }
        return -rc;
    }
    nxprof_thread_note();
    return id;
}
long long nx2_thread_result(int id) {
    if (id < 0 || id >= THREAD_MAX) return 0;
    pthread_mutex_lock(&thread_table_lock);
    long long result = thread_slots[id].used
        ? thread_slots[id].result : 0;
    pthread_mutex_unlock(&thread_table_lock);
    return result;
}
int nx2_thread_alive(int id) {
    if (id < 0 || id >= THREAD_MAX) return -EBADF;
    pthread_mutex_lock(&thread_table_lock);
    int used = thread_slots[id].used;
    pthread_mutex_unlock(&thread_table_lock);
    if (!used) return -EBADF;
    return __atomic_load_n(&thread_slots[id].done,
                           __ATOMIC_SEQ_CST) ? 0 : 1;
}
int nx2_thread_join(int id, long long timeout_ms) {
    if (id < 0 || id >= THREAD_MAX) return -EBADF;
    /* Claim the join (item 5 unsafe audit): two concurrent
       joins of one id must not both pthread_join. The
       second gets -EBUSY; a timed-out join releases the
       claim so a later join can retry. */
    pthread_mutex_lock(&thread_table_lock);
    int used = thread_slots[id].used;
    int claimed = used && !thread_slots[id].joining;
    if (claimed) thread_slots[id].joining = 1;
    pthread_mutex_unlock(&thread_table_lock);
    if (!used) return -EBADF;
    if (!claimed) return -EBUSY;
    long long deadline = timeout_ms < 0 ? -1 : now_ms() + timeout_ms;
    while (!__atomic_load_n(&thread_slots[id].done,
                            __ATOMIC_SEQ_CST)) {
        if (deadline >= 0 && now_ms() >= deadline) {
            pthread_mutex_lock(&thread_table_lock);
            thread_slots[id].joining = 0;
            pthread_mutex_unlock(&thread_table_lock);
            return -ETIMEDOUT;
        }
        struct timespec pause_ts = {0, 200000};
        nanosleep(&pause_ts, NULL);
    }
    pthread_join(thread_slots[id].thread, NULL);
    pthread_mutex_lock(&thread_table_lock);
    thread_slots[id].used = 0;
    thread_slots[id].joining = 0;
    pthread_mutex_unlock(&thread_table_lock);
    return 0;
}
long long nx2_thread_ident(void) {
    return (long long)(uintptr_t)pthread_self();
}
int nx2_thread_active(void) {
    return __atomic_load_n(&thread_active_count,
                           __ATOMIC_SEQ_CST);
}

/* Sync handle slots are reference-counted with a dying
   flag (item 5 unsafe audit): free marks the slot dying
   and destruction waits for the last in-flight/holder
   reference, so destroying a lock/event/sem/cond while
   another thread operates on it is never UB. New
   operations on a dying slot return -EBADF. */
/* Logical-owner lock: the holder is identified by
   nx2_async_owner_id() (fiber task id inside a task, else
   thread identity), not by the OS thread. A fiber task
   holding a lock may be preempted and resumed on another
   worker thread; a pthread ERRORCHECK mutex then refuses
   the unlock (EPERM) and poisons the lock. This condvar
   implementation keeps the same contract (non-recursive
   relock -EDEADLK, unlock by non-owner -EPERM, timed
   acquire -ETIMEDOUT) while allowing migration. */
long long nx2_async_owner_id(void);
void nx2_async_lock_pin(int delta);
typedef struct {
    pthread_mutex_t mutex; pthread_cond_t cond;
    long long owner; int count;
    int used; int recursive;
    int refs; int dying;
} LockSlot;
static LockSlot lock_slots[SYNC_MAX];
static pthread_mutex_t sync_table_lock = PTHREAD_MUTEX_INITIALIZER;
int nx2_lock_new(int recursive) {
    pthread_mutex_lock(&sync_table_lock);
    int id = -1;
    for (int i = 0; i < SYNC_MAX; i++)
        if (!lock_slots[i].used) { id = i; break; }
    if (id >= 0) {
        pthread_mutex_init(&lock_slots[id].mutex, NULL);
        pthread_cond_init(&lock_slots[id].cond, NULL);
        lock_slots[id].owner = 0;
        lock_slots[id].count = 0;
        lock_slots[id].used = 1;
        lock_slots[id].recursive = recursive;
        lock_slots[id].refs = 0;
        lock_slots[id].dying = 0;
    }
    pthread_mutex_unlock(&sync_table_lock);
    return id < 0 ? -ENOSPC : id;
}
static LockSlot *lock_ref(int id, int allow_dying) {
    if (id < 0 || id >= SYNC_MAX) return NULL;
    pthread_mutex_lock(&sync_table_lock);
    LockSlot *slot = &lock_slots[id];
    if (!slot->used || (slot->dying && !allow_dying))
        slot = NULL;
    else
        slot->refs++;
    pthread_mutex_unlock(&sync_table_lock);
    return slot;
}
static void lock_destroy(LockSlot *slot) {
    pthread_cond_destroy(&slot->cond);
    pthread_mutex_destroy(&slot->mutex);
    slot->used = 0;
    slot->dying = 0;
    slot->owner = 0;
    slot->count = 0;
}
static void lock_unref(LockSlot *slot) {
    pthread_mutex_lock(&sync_table_lock);
    if (--slot->refs == 0 && slot->dying)
        lock_destroy(slot);
    pthread_mutex_unlock(&sync_table_lock);
}
int nx2_lock_acquire(int id, long long timeout_ms) {
    LockSlot *slot = lock_ref(id, 0);
    if (!slot) return -EBADF;
    uintptr_t frames[NXPROF_DEPTH];
    int depth = 0;
    long long started = 0;
    if (timeout_ms != 0 && nxprof_block_enabled()) {
        depth = nxprof_capture(frames, NXPROF_DEPTH, 1);
        started = nxprof_now_ns();
    }
    long long self = nx2_async_owner_id();
    int result = 0;
    pthread_mutex_lock(&slot->mutex);
    if (slot->count > 0 && slot->owner == self) {
        if (slot->recursive) slot->count++;
        else result = -EDEADLK;
    } else if (slot->count == 0) {
        slot->owner = self;
        slot->count = 1;
    } else if (timeout_ms == 0) {
        result = -EBUSY;
    } else {
        long long deadline = timeout_ms < 0 ? -1
            : now_ms() + timeout_ms;
        while (slot->count > 0) {
            if (deadline >= 0) {
                long long remain = deadline - now_ms();
                if (remain <= 0) { result = -ETIMEDOUT; break; }
                struct timespec ts;
                clock_gettime(CLOCK_REALTIME, &ts);
                ts.tv_sec += remain / 1000;
                ts.tv_nsec += (remain % 1000) * 1000000L;
                if (ts.tv_nsec >= 1000000000L) {
                    ts.tv_sec++;
                    ts.tv_nsec -= 1000000000L;
                }
                pthread_cond_timedwait(&slot->cond,
                                       &slot->mutex, &ts);
            } else {
                pthread_cond_wait(&slot->cond, &slot->mutex);
            }
        }
        if (result == 0) {
            slot->owner = self;
            slot->count = 1;
        }
    }
    if (result == 0) nx2_async_lock_pin(1);
    pthread_mutex_unlock(&slot->mutex);
    if (started)
        nxprof_block_note_stack(NXPROF_K_LOCK,
                                nxprof_now_ns() - started,
                                frames, depth);
    /* On success the reference transfers to the holder
       and is dropped by nx2_lock_release. */
    if (result != 0) lock_unref(slot);
    return result;
}
int nx2_lock_release(int id) {
    LockSlot *slot = lock_ref(id, 1);
    if (!slot) return -EBADF;
    long long self = nx2_async_owner_id();
    int result = 0;
    pthread_mutex_lock(&slot->mutex);
    if (slot->count == 0 || slot->owner != self) {
        result = -EPERM;
    } else if (--slot->count == 0) {
        slot->owner = 0;
        pthread_cond_signal(&slot->cond);
    }
    if (result == 0) nx2_async_lock_pin(-1);
    pthread_mutex_unlock(&slot->mutex);
    lock_unref(slot);
    if (result == 0) lock_unref(slot); /* holder reference */
    return result;
}
int nx2_lock_free(int id) {
    if (id < 0 || id >= SYNC_MAX) return -EBADF;
    pthread_mutex_lock(&sync_table_lock);
    LockSlot *slot = &lock_slots[id];
    int ok = slot->used && !slot->dying;
    if (ok) {
        slot->dying = 1;
        if (slot->refs == 0)
            lock_destroy(slot);
    }
    pthread_mutex_unlock(&sync_table_lock);
    return ok ? 0 : -EBADF;
}

typedef struct {
    pthread_mutex_t mutex;
    pthread_cond_t cond;
    long long value; /* event flag or semaphore count */
    int used;
    int refs;
    int dying; /* atomic: read under the slot mutex too */
} SyncSlot;
static SyncSlot event_slots[SYNC_MAX];
static SyncSlot sem_slots[SYNC_MAX];
static int sync_new(SyncSlot *slots, long long value) {
    pthread_mutex_lock(&sync_table_lock);
    int id = -1;
    for (int i = 0; i < SYNC_MAX; i++)
        if (!slots[i].used) { id = i; break; }
    if (id >= 0) {
        pthread_mutex_init(&slots[id].mutex, NULL);
        pthread_cond_init(&slots[id].cond, NULL);
        slots[id].value = value;
        slots[id].used = 1;
        slots[id].refs = 0;
        slots[id].dying = 0;
    }
    pthread_mutex_unlock(&sync_table_lock);
    return id < 0 ? -ENOSPC : id;
}
static SyncSlot *sync_ref(SyncSlot *slots, int id) {
    if (id < 0 || id >= SYNC_MAX) return NULL;
    pthread_mutex_lock(&sync_table_lock);
    SyncSlot *slot = &slots[id];
    if (!slot->used ||
        __atomic_load_n(&slot->dying, __ATOMIC_SEQ_CST))
        slot = NULL;
    else
        slot->refs++;
    pthread_mutex_unlock(&sync_table_lock);
    return slot;
}
static void sync_unref(SyncSlot *slot) {
    pthread_mutex_lock(&sync_table_lock);
    if (--slot->refs == 0 &&
        __atomic_load_n(&slot->dying, __ATOMIC_SEQ_CST)) {
        pthread_mutex_destroy(&slot->mutex);
        pthread_cond_destroy(&slot->cond);
        slot->used = 0;
        __atomic_store_n(&slot->dying, 0, __ATOMIC_SEQ_CST);
    }
    pthread_mutex_unlock(&sync_table_lock);
}
static int sync_free(SyncSlot *slots, int id) {
    if (id < 0 || id >= SYNC_MAX) return -EBADF;
    pthread_mutex_lock(&sync_table_lock);
    SyncSlot *slot = &slots[id];
    int ok = slot->used &&
        !__atomic_load_n(&slot->dying, __ATOMIC_SEQ_CST);
    if (ok) {
        __atomic_store_n(&slot->dying, 1, __ATOMIC_SEQ_CST);
        slot->refs++; /* held across the broadcast */
    }
    pthread_mutex_unlock(&sync_table_lock);
    if (!ok) return -EBADF;
    /* Wake waiters so they observe dying and return
       -EBADF instead of waiting on a freed handle. */
    pthread_mutex_lock(&slot->mutex);
    pthread_cond_broadcast(&slot->cond);
    pthread_mutex_unlock(&slot->mutex);
    sync_unref(slot);
    return 0;
}
static int sync_wait_locked(SyncSlot *slot, long long timeout_ms) {
    if (timeout_ms < 0) {
        pthread_cond_wait(&slot->cond, &slot->mutex);
        return 0;
    }
    struct timespec deadline = deadline_ts(timeout_ms);
    int rc = pthread_cond_timedwait(&slot->cond, &slot->mutex, &deadline);
    return rc == ETIMEDOUT ? -ETIMEDOUT : rc ? -rc : 0;
}
int nx2_event_new(void) { return sync_new(event_slots, 0); }
int nx2_event_set(int id, int on) {
    SyncSlot *slot = sync_ref(event_slots, id);
    if (!slot) return -EBADF;
    pthread_mutex_lock(&slot->mutex);
    slot->value = on ? 1 : 0;
    if (on) pthread_cond_broadcast(&slot->cond);
    pthread_mutex_unlock(&slot->mutex);
    sync_unref(slot);
    return 0;
}
int nx2_event_is_set(int id) {
    SyncSlot *slot = sync_ref(event_slots, id);
    if (!slot) return -EBADF;
    pthread_mutex_lock(&slot->mutex);
    int value = slot->value ? 1 : 0;
    pthread_mutex_unlock(&slot->mutex);
    sync_unref(slot);
    return value;
}
int nx2_event_wait(int id, long long timeout_ms) {
    SyncSlot *slot = sync_ref(event_slots, id);
    if (!slot) return -EBADF;
    uintptr_t prof_frames[NXPROF_DEPTH];
    int prof_depth = 0;
    long long prof_started = 0;
    if (nxprof_block_enabled()) {
        prof_depth = nxprof_capture(prof_frames,
                                    NXPROF_DEPTH, 1);
        prof_started = nxprof_now_ns();
    }
    pthread_mutex_lock(&slot->mutex);
    long long deadline = timeout_ms < 0 ? -1 : now_ms() + timeout_ms;
    int result = 0;
    while (!slot->value) {
        if (__atomic_load_n(&slot->dying, __ATOMIC_SEQ_CST)) {
            result = -EBADF;
            break;
        }
        long long remaining = deadline < 0 ? -1 : deadline - now_ms();
        if (remaining == 0 || (deadline >= 0 && remaining < 0)) {
            result = -ETIMEDOUT;
            break;
        }
        result = sync_wait_locked(slot, remaining);
        if (result == -ETIMEDOUT && !slot->value) break;
        result = 0;
    }
    pthread_mutex_unlock(&slot->mutex);
    if (prof_started)
        nxprof_block_note_stack(NXPROF_K_EVENT,
                                nxprof_now_ns() - prof_started,
                                prof_frames, prof_depth);
    sync_unref(slot);
    return result;
}
int nx2_event_free(int id) { return sync_free(event_slots, id); }
int nx2_sem_new(long long value) {
    return value < 0 ? -EINVAL : sync_new(sem_slots, value);
}
int nx2_sem_acquire(int id, long long timeout_ms) {
    SyncSlot *slot = sync_ref(sem_slots, id);
    if (!slot) return -EBADF;
    uintptr_t prof_frames[NXPROF_DEPTH];
    int prof_depth = 0;
    long long prof_started = 0;
    if (nxprof_block_enabled()) {
        prof_depth = nxprof_capture(prof_frames,
                                    NXPROF_DEPTH, 1);
        prof_started = nxprof_now_ns();
    }
    pthread_mutex_lock(&slot->mutex);
    long long deadline = timeout_ms < 0 ? -1 : now_ms() + timeout_ms;
    int result = 0;
    while (slot->value <= 0) {
        if (__atomic_load_n(&slot->dying, __ATOMIC_SEQ_CST)) {
            result = -EBADF;
            break;
        }
        long long remaining = deadline < 0 ? -1 : deadline - now_ms();
        if (deadline >= 0 && remaining <= 0) { result = -ETIMEDOUT; break; }
        result = sync_wait_locked(slot, remaining);
        if (result == -ETIMEDOUT && slot->value <= 0) break;
        result = 0;
    }
    if (!result) slot->value--;
    pthread_mutex_unlock(&slot->mutex);
    if (prof_started)
        nxprof_block_note_stack(NXPROF_K_SEM,
                                nxprof_now_ns() - prof_started,
                                prof_frames, prof_depth);
    sync_unref(slot);
    return result;
}
int nx2_sem_release(int id) {
    SyncSlot *slot = sync_ref(sem_slots, id);
    if (!slot) return -EBADF;
    pthread_mutex_lock(&slot->mutex);
    slot->value++;
    pthread_cond_signal(&slot->cond);
    pthread_mutex_unlock(&slot->mutex);
    sync_unref(slot);
    return 0;
}
int nx2_sem_free(int id) { return sync_free(sem_slots, id); }

typedef struct { pthread_cond_t cond; int used; int refs; int dying; } CondSlot;
static CondSlot cond_slots[SYNC_MAX];
int nx2_cond_new(void) {
    pthread_mutex_lock(&sync_table_lock);
    int id = -1;
    for (int i = 0; i < SYNC_MAX; i++)
        if (!cond_slots[i].used) { id = i; break; }
    if (id >= 0) {
        pthread_cond_init(&cond_slots[id].cond, NULL);
        cond_slots[id].used = 1;
        cond_slots[id].refs = 0;
        cond_slots[id].dying = 0;
    }
    pthread_mutex_unlock(&sync_table_lock);
    return id < 0 ? -ENOSPC : id;
}
static CondSlot *cond_ref(int id) {
    if (id < 0 || id >= SYNC_MAX) return NULL;
    pthread_mutex_lock(&sync_table_lock);
    CondSlot *slot = &cond_slots[id];
    if (!slot->used || slot->dying) slot = NULL;
    else slot->refs++;
    pthread_mutex_unlock(&sync_table_lock);
    return slot;
}
static void cond_unref(CondSlot *slot) {
    pthread_mutex_lock(&sync_table_lock);
    if (--slot->refs == 0 && slot->dying) {
        pthread_cond_destroy(&slot->cond);
        slot->used = 0;
        slot->dying = 0;
    }
    pthread_mutex_unlock(&sync_table_lock);
}
int nx2_cond_wait(int id, int lock_id, long long timeout_ms) {
    CondSlot *cond = cond_ref(id);
    if (!cond) return -EBADF;
    LockSlot *lock = lock_ref(lock_id, 1);
    if (!lock || lock->recursive) {
        if (lock) lock_unref(lock);
        cond_unref(cond);
        return -EINVAL;
    }
    uintptr_t prof_frames[NXPROF_DEPTH];
    int prof_depth = 0;
    long long prof_started = 0;
    if (nxprof_block_enabled()) {
        prof_depth = nxprof_capture(prof_frames,
                                    NXPROF_DEPTH, 1);
        prof_started = nxprof_now_ns();
    }
    /* The caller holds the logical lock, not lock->mutex.
       Release the logical lock and park on the condvar
       while holding lock->mutex, so a notifier (which must
       take the logical lock, hence lock->mutex briefly, to
       change the predicate) cannot broadcast before this
       wait is registered. Reacquire the logical lock
       before returning, as pthread_cond_wait would. */
    long long self = nx2_async_owner_id();
    pthread_mutex_lock(&lock->mutex);
    if (lock->count != 1 || lock->owner != self) {
        pthread_mutex_unlock(&lock->mutex);
        lock_unref(lock);
        cond_unref(cond);
        return -EPERM;
    }
    lock->owner = 0;
    lock->count = 0;
    nx2_async_lock_pin(-1);
    pthread_cond_signal(&lock->cond);
    int rc;
    if (timeout_ms < 0)
        rc = pthread_cond_wait(&cond->cond, &lock->mutex);
    else {
        struct timespec deadline = deadline_ts(timeout_ms);
        rc = pthread_cond_timedwait(&cond->cond, &lock->mutex,
                                     &deadline);
    }
    while (lock->count > 0)
        pthread_cond_wait(&lock->cond, &lock->mutex);
    lock->owner = self;
    lock->count = 1;
    nx2_async_lock_pin(1);
    pthread_mutex_unlock(&lock->mutex);
    if (prof_started)
        nxprof_block_note_stack(NXPROF_K_COND,
                                nxprof_now_ns() - prof_started,
                                prof_frames, prof_depth);
    lock_unref(lock);
    cond_unref(cond);
    return rc == ETIMEDOUT ? -ETIMEDOUT : rc ? -rc : 0;
}
int nx2_cond_notify(int id, int all) {
    CondSlot *cond = cond_ref(id);
    if (!cond) return -EBADF;
    if (all) pthread_cond_broadcast(&cond->cond);
    else pthread_cond_signal(&cond->cond);
    cond_unref(cond);
    return 0;
}
int nx2_cond_free(int id) {
    if (id < 0 || id >= SYNC_MAX) return -EBADF;
    pthread_mutex_lock(&sync_table_lock);
    CondSlot *cond = &cond_slots[id];
    int ok = cond->used && !cond->dying;
    if (ok) {
        cond->dying = 1;
        cond->refs++; /* held across the broadcast */
    }
    pthread_mutex_unlock(&sync_table_lock);
    if (!ok) return -EBADF;
    pthread_cond_broadcast(&cond->cond);
    cond_unref(cond);
    return 0;
}

