// SPDX-License-Identifier: MIT
#ifndef _NIX_SYS_EVENT_H
#define _NIX_SYS_EVENT_H
#include <stdint.h>
#include <sys/types.h>
struct kevent {
    uintptr_t ident;
    short filter;
    unsigned short flags;
    unsigned int fflags;
    intptr_t data;
    void *udata;
};
#define EVFILT_READ (-1)
#define EVFILT_WRITE (-2)
#define EVFILT_AIO (-3)
#define EVFILT_VNODE (-4)
#define EVFILT_PROC (-5)
#define EVFILT_SIGNAL (-6)
#define EVFILT_TIMER (-7)
#define EV_ADD 0x0001
#define EV_DELETE 0x0002
#define EV_ENABLE 0x0004
#define EV_DISABLE 0x0008
#define EV_ONESHOT 0x0010
#define EV_CLEAR 0x0020
#define EV_EOF 0x8000
#define EV_ERROR 0x4000
#define EV_SET(kevp, a, b, c, d, e, f) do { \
    struct kevent *__k = (kevp); \
    __k->ident = (a); __k->filter = (b); __k->flags = (c); \
    __k->fflags = (d); __k->data = (e); __k->udata = (f); \
} while (0)
int kqueue(void);
struct timespec;
int kevent(int, const struct kevent *, int, struct kevent *, int,
           const struct timespec *);
#endif
