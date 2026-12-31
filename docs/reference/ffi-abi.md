# FFI and ABI

extern requires unsafe; FFI-safe shapes only at library boundary (aggregate struct-by-value beyond eightbyte rejected, 0.51); C layout, packed align 1; Win64/SysV/AAPCS64 verified vs clang; targets x86-64 native, AArch64/ARMv7/RISC-V qemu-executed + boot, Windows Wine, macOS link-only. See SEMANTICS S7/S8.

```Nox
print(42);
```
```output
42
```
