# `std/sha256_hw.nx`

Import: `import "std/sha256_hw.nx";` (or the `std:` form where documented in STDLIB.md/NUI.md/WEB.md).

Declarations: 9 top-level, 0 methods.

- `function sha256_hw_force_scalar_for_test` — `function sha256_hw_force_scalar_for_test(force:bool):void {`
- `function sha256_hw_path_name` — `function sha256_hw_path_name():string {`
- `function sha256_hw_cpuid_max_leaf` — `function sha256_hw_cpuid_max_leaf():long long {`
- `function sha256_hw_cpuid_leaf1_ecx` — `function sha256_hw_cpuid_leaf1_ecx():long long {`
- `function sha256_hw_cpuid_leaf7_ebx` — `function sha256_hw_cpuid_leaf7_ebx():long long {`
- `function sha256_hw_detect` — `function sha256_hw_detect():bool {`
- `function sha256_hw_available` — `function sha256_hw_available():bool {`
- `class Sha256Hw` — `class Sha256Hw {`
- `function sha256_hw_compress_blocks` — `function sha256_hw_compress_blocks(data:String, offset:long long,blocks:long long, state:String):String {`
