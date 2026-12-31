# Performance and the --cpu flag

## The problem

Your program is correct but slower than the C version, or you
want the compiler to use newer CPU instructions (AVX2 and
friends) without breaking the binary on older machines.

## Why this feature exists

Nox keeps checked arithmetic on: overflow traps instead of
wrapping silently. That costs a little against unchecked C.
Measured honestly (0.86 run, nine kernels, LLVM 19.1.1, checks
on): geomean 1.094x C, six established kernels 1.040x C,
compile time 0.100 s for a kernel, binaries about 16 KB. The
0.84 run measured 1.065x / 1.002x; cross-run ratios are not
comparable because machine contention differed (an interleaved
A/B of 0.85 vs 0.86 was identical), so neither run proves the
other wrong. Nox was the fastest checked language in that set
(Zig ReleaseSafe 1.313x in the 0.86 run).

Since 0.86 both drivers accept an opt-in CPU level:

```text
./nxc-self build app.nx -O2 --cpu x86-64-v3 -o app
```

Levels: `generic` (default), `x86-64-v2`, `x86-64-v3`,
`x86-64-v4`. On the bench host x86-64-v3 made the map kernel
about 7-11% faster. The default stays `generic` on purpose:
a v3 binary requires a v3 CPU and will crash with an illegal
instruction on older hardware.

## What breaks without it

Without an opt-in flag the choice is bad both ways: defaulting
to v3 silently breaks old machines, and never using newer
instructions leaves measured speed on the table for programs
that only run on known hardware.

## Syntax

The flag is a driver option, not language syntax. This program
builds identically with and without `--cpu`; only the emitted
machine code changes.

```Nox
let total:long long=0;
for i in range(1,1000001) { total=total+i; }
print(total);
```
```output
500000500000
```

Build it both ways and compare:

```text
./nxc-self build sum.nx -O2 -o sum-generic
./nxc-self build sum.nx -O2 --cpu x86-64-v3 -o sum-v3
```

An unknown level, or `--cpu` on a non-x86 target, is an error
(exit 2), never a silent fallback.

## Exercise

Build the program above with `--cpu generic` and with
`--cpu x86-64-v3`, run both, and confirm the output is the
same. Then try `--cpu x86-64-v9` and read the error.

Solution: both print `500000500000`; the bogus level is
rejected by the driver before compiling.

## Common mistake

Shipping a `--cpu x86-64-v3` binary to users whose CPUs you do
not control. The failure is an illegal-instruction crash at
runtime, not a clean error. Use the flag only when you know
the deployment CPU level; otherwise keep the generic default.
Checked arithmetic also stays on at every level: `--cpu` never
removes overflow traps.
