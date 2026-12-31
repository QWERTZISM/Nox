// SPDX-License-Identifier: MIT
#ifndef _NIX_PTHREAD_H
#define _NIX_PTHREAD_H
#include "_nix_libc.h"
#include <stddef.h>
#include <sys/types.h>
#include <time.h>
#include <sched.h>
#if defined(_NIX_MACOS)
typedef struct _opaque_pthread_t *pthread_t;
typedef struct { long __sig; char __opaque[56]; } pthread_attr_t;
typedef struct { long __sig; char __opaque[56]; } pthread_mutex_t;
typedef struct { long __sig; char __opaque[40]; } pthread_cond_t;
typedef struct { long __sig; char __opaque[8]; } pthread_mutexattr_t;
typedef struct { long __sig; char __opaque[8]; } pthread_condattr_t;
typedef struct { long __sig; char __opaque[8]; } pthread_once_t;
typedef unsigned long pthread_key_t;
#define PTHREAD_MUTEX_INITIALIZER { 0x32AAABA7L, { 0 } }
#define PTHREAD_COND_INITIALIZER { 0x3CB0B1BBL, { 0 } }
#define PTHREAD_ONCE_INIT { 0x30B1BCBAL, { 0 } }
#else
typedef unsigned long pthread_t;
#if defined(_NIX_ARCH_AARCH64)
typedef struct { char __size[64]; long __align; } pthread_attr_t;
typedef struct { char __size[48]; long __align; } pthread_mutex_t;
typedef struct { char __size[48]; long long __align; } pthread_cond_t;
typedef struct { char __size[8]; long __align; } pthread_mutexattr_t;
typedef struct { char __size[8]; long __align; } pthread_condattr_t;
#elif defined(_NIX_ARCH_ARM32)
typedef struct { char __size[36]; int __align; } pthread_attr_t;
typedef struct { char __size[24]; int __align; } pthread_mutex_t;
typedef struct { char __size[48]; long long __align; } pthread_cond_t;
typedef struct { char __size[4]; int __align; } pthread_mutexattr_t;
typedef struct { char __size[4]; int __align; } pthread_condattr_t;
#else
typedef struct { char __size[56]; long __align; } pthread_attr_t;
typedef struct { char __size[40]; long __align; } pthread_mutex_t;
typedef struct { char __size[48]; long long __align; } pthread_cond_t;
typedef struct { char __size[4]; int __align; } pthread_mutexattr_t;
typedef struct { char __size[4]; int __align; } pthread_condattr_t;
#endif
typedef int pthread_once_t;
typedef unsigned int pthread_key_t;
typedef int pthread_spinlock_t;
typedef struct { char __size[56]; long __align; } pthread_rwlock_t;
typedef struct { char __size[8]; long __align; } pthread_rwlockattr_t;
typedef struct { char __size[32]; long __align; } pthread_barrier_t;
typedef struct { char __size[4]; int __align; } pthread_barrierattr_t;
#define PTHREAD_MUTEX_INITIALIZER { { 0 }, 0 }
#define PTHREAD_COND_INITIALIZER { { 0 }, 0 }
#define PTHREAD_ONCE_INIT 0
#define PTHREAD_RWLOCK_INITIALIZER { { 0 }, 0 }
#endif
#define PTHREAD_CREATE_JOINABLE 0
#define PTHREAD_CREATE_DETACHED 1
#define PTHREAD_MUTEX_NORMAL 0
#define PTHREAD_MUTEX_RECURSIVE 1
#define PTHREAD_MUTEX_ERRORCHECK 2
#define PTHREAD_MUTEX_DEFAULT PTHREAD_MUTEX_NORMAL
#define PTHREAD_PROCESS_PRIVATE 0
#define PTHREAD_PROCESS_SHARED 1
#define PTHREAD_CANCEL_ENABLE 0
#define PTHREAD_CANCEL_DISABLE 1
#define PTHREAD_CANCEL_DEFERRED 0
#define PTHREAD_CANCEL_ASYNCHRONOUS 1
#define PTHREAD_CANCELED ((void *)-1)
int pthread_create(pthread_t *, const pthread_attr_t *,
                   void *(*)(void *), void *);
int pthread_join(pthread_t, void **);
int pthread_detach(pthread_t);
pthread_t pthread_self(void);
int pthread_equal(pthread_t, pthread_t);
void pthread_exit(void *);
int pthread_cancel(pthread_t);
int pthread_setcancelstate(int, int *);
int pthread_setcanceltype(int, int *);
void pthread_testcancel(void);
int pthread_once(pthread_once_t *, void (*)(void));
int pthread_mutex_init(pthread_mutex_t *, const pthread_mutexattr_t *);
int pthread_mutex_destroy(pthread_mutex_t *);
int pthread_mutex_lock(pthread_mutex_t *);
int pthread_mutex_trylock(pthread_mutex_t *);
int pthread_mutex_timedlock(pthread_mutex_t *, const struct timespec *);
int pthread_mutex_unlock(pthread_mutex_t *);
int pthread_mutexattr_init(pthread_mutexattr_t *);
int pthread_mutexattr_destroy(pthread_mutexattr_t *);
int pthread_mutexattr_settype(pthread_mutexattr_t *, int);
int pthread_mutexattr_gettype(const pthread_mutexattr_t *, int *);
int pthread_cond_init(pthread_cond_t *, const pthread_condattr_t *);
int pthread_cond_destroy(pthread_cond_t *);
int pthread_cond_wait(pthread_cond_t *, pthread_mutex_t *);
int pthread_cond_timedwait(pthread_cond_t *, pthread_mutex_t *,
                           const struct timespec *);
int pthread_cond_signal(pthread_cond_t *);
int pthread_cond_broadcast(pthread_cond_t *);
int pthread_condattr_init(pthread_condattr_t *);
int pthread_condattr_destroy(pthread_condattr_t *);
int pthread_condattr_setclock(pthread_condattr_t *, clockid_t);
int pthread_attr_init(pthread_attr_t *);
int pthread_attr_destroy(pthread_attr_t *);
int pthread_attr_setdetachstate(pthread_attr_t *, int);
int pthread_attr_getdetachstate(const pthread_attr_t *, int *);
int pthread_attr_setstacksize(pthread_attr_t *, size_t);
int pthread_attr_getstacksize(const pthread_attr_t *, size_t *);
int pthread_attr_setguardsize(pthread_attr_t *, size_t);
int pthread_key_create(pthread_key_t *, void (*)(void *));
int pthread_key_delete(pthread_key_t);
void *pthread_getspecific(pthread_key_t);
int pthread_setspecific(pthread_key_t, const void *);
int pthread_setschedparam(pthread_t, int, const struct sched_param *);
int pthread_getschedparam(pthread_t, int *, struct sched_param *);
int pthread_setname_np(pthread_t, const char *);
#endif
