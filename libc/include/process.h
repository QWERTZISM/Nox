// SPDX-License-Identifier: MIT
#ifndef _NIX_PROCESS_H
#define _NIX_PROCESS_H
#include <stdint.h>
#define _P_WAIT 0
#define _P_NOWAIT 1
#define _P_OVERLAY 2
intptr_t _spawnvp(int, const char *, const char *const *);
intptr_t _spawnv(int, const char *, const char *const *);
intptr_t _spawnlp(int, const char *, const char *, ...);
int _getpid(void);
unsigned long _beginthreadex(void *, unsigned int,
                             unsigned int (__stdcall *)(void *),
                             void *, unsigned int, unsigned int *);
void _endthreadex(unsigned int);
#endif
