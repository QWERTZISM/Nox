# Nox 0.122.1

This development prerelease brings faster substring search, prefix and suffix comparisons, and byte-vector initialization without changing Nox syntax. It also improves constant division, LLVM initialization and native Linux linking. The kits include the standard library, Nui and installation scripts for Linux x86-64, Windows x86-64 and macOS on Intel and Apple Silicon. See [installation and prerequisites](https://github.com/QWERTZISM/Nox/blob/v0.122.1/KIT.md).

On our Linux x86-64 VM, the mixed-text search benchmark fell from 188 to 11.7 ms. The same program took longer to compile and grew by about 4 KiB. See [measurements and limitations](https://github.com/QWERTZISM/Nox/blob/v0.122.1/docs/PERFORMANCE.md). Packed relocations are optional and require a compatible Linux loader. The full regression suite remains outstanding.
