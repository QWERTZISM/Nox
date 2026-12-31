// SPDX-License-Identifier: MIT
#ifndef _NIX_IO_H
#define _NIX_IO_H
#include <stddef.h>
#include <sys/types.h>
#define F_OK 0
#define X_OK 1
#define W_OK 2
#define R_OK 4
int _access(const char *, int);
int _chmod(const char *, int);
int _open(const char *, int, ...);
int _close(int);
int _read(int, void *, unsigned int);
int _write(int, const void *, unsigned int);
long _lseek(int, long, int);
long long _lseeki64(int, long long, int);
int _isatty(int);
int _fileno(void *);
int _setmode(int, int);
int _dup(int);
int _dup2(int, int);
int _pipe(int *, unsigned int, int);
int _unlink(const char *);
int _rename(const char *, const char *);
long _filelength(int);
int _eof(int);
int _commit(int);
int _open_osfhandle(long long, int); /* item28-B */
long long _get_osfhandle(int);
typedef long long __int64;
int _chsize_s(int, __int64);
#endif
