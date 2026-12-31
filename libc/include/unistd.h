// SPDX-License-Identifier: MIT
#ifndef _NIX_UNISTD_H
#define _NIX_UNISTD_H
#include "_nix_libc.h"
#include <stddef.h>
#include <sys/types.h>
#if defined(_NIX_WINDOWS)
#include <io.h>
#else
#define STDIN_FILENO 0
#define STDOUT_FILENO 1
#define STDERR_FILENO 2
#define F_OK 0
#define X_OK 1
#define W_OK 2
#define R_OK 4
#define SEEK_SET 0
#define SEEK_CUR 1
#define SEEK_END 2
ssize_t read(int, void *, size_t);
ssize_t write(int, const void *, size_t);
int close(int);
int access(const char *, int);
int faccessat(int, const char *, int, int);
off_t lseek(int, off_t, int);
int dup(int);
int dup2(int, int);
int dup3(int, int, int);
int pipe(int[2]);
int pipe2(int[2], int);
pid_t fork(void);
pid_t vfork(void);
int execl(const char *, const char *, ...);
int execv(const char *, char *const *);
int execle(const char *, const char *, ...);
int execve(const char *, char *const *, char *const *);
int execlp(const char *, const char *, ...);
int execvp(const char *, char *const *);
pid_t getpid(void);
pid_t getppid(void);
pid_t getpgrp(void);
pid_t setsid(void);
int setpgid(pid_t, pid_t);
uid_t getuid(void);
uid_t geteuid(void);
gid_t getgid(void);
gid_t getegid(void);
int setuid(uid_t);
int setgid(gid_t);
int seteuid(uid_t);
int setegid(gid_t);
int getgroups(int, gid_t *);
char *getcwd(char *, size_t);
int chdir(const char *);
int fchdir(int);
int rmdir(const char *);
int unlink(const char *);
int unlinkat(int, const char *, int);
int link(const char *, const char *);
int symlink(const char *, const char *);
ssize_t readlink(const char *, char *, size_t);
int truncate(const char *, off_t);
int ftruncate(int, off_t);
int fsync(int);
int fdatasync(int);
int isatty(int);
char *ttyname(int);
unsigned int sleep(unsigned int);
int usleep(useconds_t);
int gethostname(char *, size_t);
int sethostname(const char *, size_t);
long sysconf(int);
long pathconf(const char *, int);
int getpagesize(void);
int getentropy(void *, size_t);
int daemon(int, int);
void sync(void);
int pause(void);
#define _SC_PAGESIZE 30
#define _SC_PAGE_SIZE _SC_PAGESIZE
#define _SC_NPROCESSORS_ONLN 84
#define _SC_NPROCESSORS_CONF 83
#define _SC_PHYS_PAGES 85
#define _SC_AVPHYS_PAGES 86
#define _SC_OPEN_MAX 4
#define _SC_CLK_TCK 2
#define _SC_ARG_MAX 0
#define _SC_CHILD_MAX 1
#define _SC_HOST_NAME_MAX 180
#define _SC_LOGIN_NAME_MAX 71
#define _SC_TTY_NAME_MAX 72
#define _SC_VERSION 29
#endif
#endif
