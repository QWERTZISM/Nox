// SPDX-License-Identifier: MIT
#ifndef _NIX_DIRECT_H
#define _NIX_DIRECT_H
int _mkdir(const char *);
int _rmdir(const char *);
char *_getcwd(char *, int);
int _chdir(const char *);
int _getdrive(void);
#endif
