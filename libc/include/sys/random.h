// SPDX-License-Identifier: MIT
#ifndef _NIX_SYS_RANDOM_H
#define _NIX_SYS_RANDOM_H
#include <stddef.h>
#include <sys/types.h>
#define GRND_NONBLOCK 1
#define GRND_RANDOM 2
ssize_t getrandom(void *, size_t, unsigned int);
int getentropy(void *, size_t);
#endif
