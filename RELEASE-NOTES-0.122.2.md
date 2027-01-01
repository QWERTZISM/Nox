# Nox 0.122.2 development prerelease

Separate builds compile independent modules in parallel, verify cached objects and reuse unchanged links on supported Linux systems. Direct builds stream LLVM units to reduce memory use. Generic calls reuse validated specializations and unsigned scaling preserves overflow traps. Kits include launcher helpers, the standard library and Nui. See [measurements and limitations](docs/PERFORMANCE.md#13-incremental-builds-and-checked-specialization) and [installation](KIT.md). The full legacy regression suite remains outstanding.
