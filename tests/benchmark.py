"""Linux benchmark. Run from the source root with one or more compiler paths."""
import argparse
import os
from statistics import median
from time import perf_counter
import subprocess

def measure(driver, mode):
    start = perf_counter()
    pid = os.fork()
    if not pid:
        with open(os.devnull, 'w') as sink:
            os.dup2(sink.fileno(), 1)
        os.execv(driver, [driver, mode, 'compiler.nx'])
    _, status, usage = os.wait4(pid, 0)
    if status:
        raise RuntimeError((driver, mode, status))
    return perf_counter() - start, usage.ru_maxrss

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument('drivers', nargs='*', default=['./nxc-self'])
parser.add_argument('--runs', type=int, default=5)
args = parser.parse_args()
if args.runs < 1:
    parser.error('runs must be positive')
for mode in ('check', 'ir'):
    results = {driver: [] for driver in args.drivers}
    for driver in results:
        output = subprocess.check_output([driver, mode, 'compiler.nx'])
        if mode == 'ir' and b'define i32 @main' not in output:
            raise ValueError('missing main')
        del output
    for i in range(args.runs):
        for driver in (reversed(results) if i % 2 else results):
            results[driver].append(measure(driver, mode))
    for driver, samples in results.items():
        times, peaks = zip(*samples)
        print(mode, driver, len(samples), 'runs, median',
              round(median(times)*1000, 1), 'ms, median peak', median(peaks), 'KiB')
