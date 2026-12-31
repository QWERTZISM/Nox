"""Run from the source root on Linux with one or more driver paths."""
import os
import statistics
import sys

if len(sys.argv) < 2:
    sys.exit('usage: python3 tests/peak_memory.py ./nxc-self [other-driver ...]')
for compiler in sys.argv[1:]:
    samples = []
    for _ in range(3):
        pid = os.fork()
        if pid == 0:
            os.execv(compiler, [compiler, 'check', 'compiler.nx'])
        _, status, usage = os.wait4(pid, 0)
        if status:
            sys.exit(f'{compiler} failed with status {os.waitstatus_to_exitcode(status)}')
        samples.append(usage.ru_maxrss)
    print(compiler, 'peak RSS in KiB', samples, 'median', statistics.median(samples))
