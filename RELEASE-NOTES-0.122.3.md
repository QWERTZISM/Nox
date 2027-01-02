# Nox 0.122.3 development prerelease

This release fixes array debug metadata and unsafe editor temporary-file reuse,
reduces cold check overhead and adds ABI, runtime, size and archive regression
checks. No syntax changes. The compiler remains pre-1.0 and the complete
historical regression suite is outstanding.

## Experimental Linux ARM compilers

Use linux-arm64 for AArch64 or linux-armv7 for 32-bit ARMv7 hard-float.
Extract and run `sh ./install.sh` on Debian 13 with matching userland.
The native compiler needs LLVM 19 and GCC. Try `nox build hello.nx -o hello`.
The ARM kits include standard library sources, runtime objects and Nui.
CI uses QEMU for ARM compiler execution, linking, vector output and offscreen
Nui. Physical boards, desktop windows and native project helpers are unverified
on ARM. Use the direct compiler there. The additional native project helpers
are included only in the Linux x86-64 kit.

## Local Linux x86-64 benchmark

Median elapsed milliseconds for 21 alternating process launches after warmup,
pinned to one logical CPU. Includes startup and output. Every result was checked.
A dash indicates no comparable run.

| Program | Nox | Mach | Sweat | TAS | Zev |
|---|---:|---:|---:|---:|---:|
| Recursive Fibonacci 31 | 4.559 | 3.308 | 6.626 | 3.559 | — |
| 50 million LCG steps | 14.533 | — | — | 64.543 | 63.265 |

Nox used -O2 and LLVM 19.1.7, Mach 8.29.0 used release, TAS 7.114.514
used the glitchless C backend. Sweat and Zev used existing benchmark binaries
from the earlier reviews. Sweat gets 31 from argument length. TAS uses tail
calls for the LCG. Outputs were 1346269 and 1042931114. These small programs
allow compiler specialization and do not establish an overall ranking.
Kakko emits a prebuilt executable and cannot compile these programs.
