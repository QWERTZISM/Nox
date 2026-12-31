#!/bin/sh
# Run from the project root on Linux after make test.
set -eu
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
cat >"$tmp/wrap.c" <<'C'
#include <stdlib.h>
#include <unistd.h>
int __real_dup(int);
int __real_close(int);
static int duplicated = -1;
static int closed;
static void check_exit(void) {
    if (closed != 1) abort();
}
int __wrap_dup(int source) {
    if (source != STDOUT_FILENO || duplicated != -1) abort();
    duplicated = __real_dup(source);
    if (duplicated < 0 || atexit(check_exit)) abort();
    return duplicated;
}
int __wrap_close(int fd) {
    if (fd != duplicated || ++closed != 1) abort();
    return __real_close(fd);
}
C
printf 'duplicate open\noriginal stdout still open\n' >"$tmp/expected"
for driver in ./nxc ./nxc-hybrid ./nxc-self; do
    for level in -O0 -O2; do
        obj="$tmp/$(basename "$driver")$level.o"
        "$driver" obj examples/mini_fd.nx "$level" -o "$obj"
        cc "$obj" "$tmp/wrap.c" -Wl,--wrap=dup,--wrap=close -o "$tmp/probe"
        "$tmp/probe" >"$tmp/output"
        cmp "$tmp/expected" "$tmp/output"
    done
done
echo "Descriptor ownership verified for three drivers at -O0 and -O2"
