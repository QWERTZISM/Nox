# nixdrv — Nox-written Linux kernel module (item 18)

A character device whose **policy and state are written in Nox**
(`driver.nx`, 387 lines, zero `unsafe`, zero `extern`), with a thin
C kernel glue shim (`shim.c`, 355 lines) that only does what Nox
cannot express against kernel headers: `miscdevice` registration,
`copy_to/from_user`, a mutex, `/proc` formatting, `printk`, and a
strong `nix_panic_handler` (printk + `panic`, overriding the weak
freestanding default). Separate from the distro tree; local only.

## Device

- `/dev/nixdrv` (miscdevice, dynamic minor), `/proc/nixdrv` stats.
- 128-byte buffer held in Nox as 16 static `uint64` words (static
  lets are scalar-only; byte pack/unpack is Nox code).
- Exclusive open: second opener gets `-EBUSY`.
- `write` replaces content from offset 0, capped at 128, returns
  accepted count. `read` honours file position, EOF is 0.
  `llseek` clamps to `0..len`.
- `ioctl` numbers `_IOWR('N', cmd, long long)`, arg by value,
  result by return value (negative = errno), see `nixdrv_uapi.h`:
  0 GET_LEN, 1 GET_CAP, 2 CHECKSUM (FNV-1a32), 3 TRANSFORM
  (XOR key byte), 4 GET_OPENS, 5 GET_WRITES, 6 GET_READS,
  7 CLEAR, 8 APPEND_BYTE. Unknown cmd → `-ENOTTY`, bad key →
  `-EINVAL`, append when full → `-ENOSPC`.
- Checked arithmetic in Nox: an overflow panics through
  `nix_panic_handler` → kernel `panic`. Fail-stop, labelled.

## Build (verified against extracted tree)

Kernel headers and QEMU are **not** in this zip; they were Ubuntu
noble packages extracted user-locally (no sudo, no system install):

- `linux-image-6.8.0-163-generic`, `linux-headers-6.8.0-163-generic`,
  `linux-headers-6.8.0-163`, `qemu-system-x86`, `qemu-system-common`,
  `qemu-system-data`, `libfuse3-3`, `busybox-static`
  (dpkg-deb -x into `~/workspace/toolchains/kernel-6.8/root`).

```sh
# from this directory; NXC defaults to ../../nxc-self
make -C ~/workspace/toolchains/kernel-6.8/root/usr/src/linux-headers-6.8.0-163-generic \
     M=$PWD NXC=$PWD/../../nxc-self modules
# any distro headers work the same way:
make -C /lib/modules/$(uname -r)/build M=$PWD modules
```

`driver_nx.o` is produced by `nxc-self obj driver.nx
--freestanding --target x86_64 -O2` (RIP-relative, `nx_`-prefixed
exports, no undefined symbols); kbuild links it with `shim.o` into
`nixdrv.ko` via modpost. Undefined symbols in the `.ko` are kernel
symbols only (misc/proc/seq/mutex/copy/printk/panic + compiler
runtime guards).

## QEMU proof

```sh
sh test/run_qemu.sh            # uses ./nixdrv.ko
KO=/path/nixdrv.ko sh test/run_qemu.sh
```

Builds the static userspace test, assembles an initramfs
(busybox + init + test + module), boots
`vmlinuz-6.8.0-163-generic` under QEMU 8.2.2 (TCG, `-nic none`),
and in the guest: insmod → 40 exact checks → rmmod → insmod →
40 checks again → rmmod → dmesg. Checks cover read/write/lseek,
ioctl len/cap/checksum/transform/append/stats, oversize write,
bad ioctl, bad key, second-open EBUSY, 4-child concurrent open
serialisation, `/proc` stats, persistence across close, clear.
Serial log in `build/qemu.log`; exit 0 iff two
`NIXDRV-TEST PASS 40/40` and `NIXDRV-QEMU-DONE`.

## Honest limits

- QEMU guest only, **no real hardware claim**. Virtual device is
  the miscdevice itself; no PCI/MMIO/DMA/IRQ driver depth.
- Module is **unsigned**: guest kernel taints
  (`module verification failed ... tainting kernel`,
  `CONFIG_MODULE_SIG_FORCE` unset on Ubuntu generic). Signing
  needs a key the owner controls; not done, labelled.
- x86-64 only; Windows driver not attempted (no Windows VM
  toolchain here), macOS extensions excluded by queue design.
- Single global device state, one mutex, byte-at-a-time user
  copies (correctness proof, not a performance claim).
- Panic in Nox code panics the whole guest kernel by design.
