# `std/cpu.nx`

Import: `import "std/cpu.nx";` (or the `std:` form where documented in STDLIB.md/NUI.md/WEB.md).

Declarations: 25 top-level, 0 methods.

- `struct CpuFeatures` — `struct CpuFeatures {`
- `struct CpuidRegs` — `struct CpuidRegs { a:int; b:int; c:int; d:int; }`
- `function cpui_bit` — `function cpui_bit(reg:int,bit:int):bool {`
- `function cpui_regs` — `function cpui_regs(leaf:int,sub:int):CpuidRegs {`
- `function cpui_xcr0_low` — `function cpui_xcr0_low():int {`
- `function cpui_probe` — `function cpui_probe():long long {`
- `function cpu_feature_mask` — `function cpu_feature_mask():long long {`
- `function cpu_is_x86_64` — `function cpu_is_x86_64():bool {return target_is_x86_64();}`
- `function cpui_has` — `function cpui_has(bit:long long):bool {`
- `function cpu_has_sse2` — `function cpu_has_sse2():bool {return cpui_has(0);}`
- `function cpu_has_sse3` — `function cpu_has_sse3():bool {return cpui_has(1);}`
- `function cpu_has_ssse3` — `function cpu_has_ssse3():bool {return cpui_has(2);}`
- `function cpu_has_sse41` — `function cpu_has_sse41():bool {return cpui_has(3);}`
- `function cpu_has_sse42` — `function cpu_has_sse42():bool {return cpui_has(4);}`
- `function cpu_has_popcnt` — `function cpu_has_popcnt():bool {return cpui_has(5);}`
- `function cpu_has_aes` — `function cpu_has_aes():bool {return cpui_has(6);}`
- `function cpu_has_pclmulqdq` — `function cpu_has_pclmulqdq():bool {return cpui_has(7);}`
- `function cpu_has_avx` — `function cpu_has_avx():bool {return cpui_has(8);}`
- `function cpu_has_avx2` — `function cpu_has_avx2():bool {return cpui_has(9);}`
- `function cpu_has_fma` — `function cpu_has_fma():bool {return cpui_has(10);}`
- `function cpu_has_bmi1` — `function cpu_has_bmi1():bool {return cpui_has(11);}`
- `function cpu_has_bmi2` — `function cpu_has_bmi2():bool {return cpui_has(12);}`
- `function cpu_has_sha_ni` — `function cpu_has_sha_ni():bool {return cpui_has(13);}`
- `function cpu_has_os_ymm` — `function cpu_has_os_ymm():bool {return cpui_has(14);}`
- `function cpu_features` — `function cpu_features():CpuFeatures {`
