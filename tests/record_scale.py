"""Measure Nox record lookup and check specialization boundaries on Linux."""
import os
from pathlib import Path
import statistics
import subprocess
import sys
import tempfile
import time

driver = sys.argv[1] if len(sys.argv) > 1 else './nxc-self'

def measure(path):
    start = time.monotonic()
    pid = os.fork()
    if pid == 0:
        os.execv(driver, [driver, 'check', str(path)])
    _, status, usage = os.wait4(pid, 0)
    if status:
        sys.exit(f'{driver} failed with status {os.waitstatus_to_exitcode(status)}')
    return time.monotonic() - start, usage.ru_maxrss

with tempfile.TemporaryDirectory() as directory:
    path = Path(directory) / 'records.nx'
    for count in (18, 64, 256, 512, 1024):
        declarations = ''.join(f'struct T{i} {{n:int;}}\n' for i in range(count))
        path.write_text(declarations + f'let a=T0(7);let b=T{count-1}(35);print(a.n+b.n);')
        times, sizes = zip(*(measure(path) for _ in range(3)))
        print(f'{count} types, median {statistics.median(times):.3f} s, '
              f'median peak RSS {statistics.median(sizes)} KiB', flush=True)

    generic = declarations + 'function id<T>(v:T):T{return v;}\n'
    calls = [f'let x{i}=id<T{i}>(T{i}({i}));\n' for i in range(513)]
    path.write_text(generic + ''.join(calls[:512]) + 'let y=id<T0>(T0(0));')
    measure(path)
    path.write_text(generic + ''.join(calls))
    result = subprocess.run([driver, 'check', path], text=True, capture_output=True)
    if result.returncode != 1 or 'generic instance limit' not in result.stdout + result.stderr:
        sys.exit(f'expected specialization limit diagnostic, got {result}')
    print('512 distinct specializations and reuse passed, 513 rejected')
