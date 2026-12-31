// SPDX-License-Identifier: MIT
#ifndef _NIX_SYS_TIME_H
#define _NIX_SYS_TIME_H
#include <time.h>
#include <sys/types.h>
int gettimeofday(struct timeval *, void *);
int settimeofday(const struct timeval *, const void *);
struct itimerval {
    struct timeval it_interval;
    struct timeval it_value;
};
#define ITIMER_REAL 0
#define ITIMER_VIRTUAL 1
#define ITIMER_PROF 2
int getitimer(int, struct itimerval *);
int setitimer(int, const struct itimerval *, struct itimerval *);
#endif
