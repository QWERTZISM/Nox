#!/bin/sh
# run_qemu.sh - build the nixdrv userspace test, assemble an
# initramfs (busybox + init + test + nixdrv.ko) and boot it under
# QEMU with the Ubuntu 6.8 kernel. Local only; invoke via sh
# (the zip loses +x):
#
#   sh test/run_qemu.sh [path/to/nixdrv.ko]
#
# Env overrides:
#   KO       module path        (default: <project>/nixdrv.ko, or $1)
#   KERNEL   vmlinuz path       (default: toolchains/kernel-6.8 6.8.0-163)
#   QEMU     qemu-system-x86_64 (default: toolchains/kernel-6.8 build)
#   BUSYBOX  busybox binary, or a busybox-static .deb to extract
#            (default: toolchains/kernel-6.8/debs/busybox-static_*.deb)
#   CC       C compiler         (default: gcc)
#   TIMEOUT  QEMU timeout secs  (default: 60)
#   DRY_RUN  =1: build test + assemble initramfs only, do not boot
#            (the .ko may be absent in this mode; labelled as such)
#
# Artifacts in <project>/build/: nixdrv_test, initramfs.cpio.gz,
# qemu.log. Exit 0 iff the serial log shows two "NIXDRV-TEST PASS"
# lines (fresh module each cycle) and NIXDRV-QEMU-DONE.
set -u

TEST_DIR=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
PROJECT_DIR=$(dirname -- "$TEST_DIR")
BUILD_DIR="$PROJECT_DIR/build"
ROOT="$BUILD_DIR/initramfs-root"
TIMEOUT=${TIMEOUT:-60}
CC=${CC:-gcc}
DRY_RUN=${DRY_RUN:-0}

KERNEL=${KERNEL:-"$HOME/workspace/toolchains/kernel-6.8/root/boot/vmlinuz-6.8.0-163-generic"}
QEMU=${QEMU:-"$HOME/workspace/toolchains/kernel-6.8/root/usr/bin/qemu-system-x86_64"}
KO=${KO:-${1:-"$PROJECT_DIR/nixdrv.ko"}}

fail() {
    echo "NIXDRV-HARNESS FAIL: $*" >&2
    exit 1
}

mkdir -p "$BUILD_DIR" || fail "cannot create $BUILD_DIR"

# ---- 1. build the userspace test (static preferred) -----------------
echo "NIXDRV-HARNESS building test with $CC -static"
if "$CC" -static -O2 -Wall -Wextra -o "$BUILD_DIR/nixdrv_test" \
        "$TEST_DIR/nixdrv_test.c"; then
    echo "NIXDRV-HARNESS static build OK: $BUILD_DIR/nixdrv_test"
else
    echo "NIXDRV-HARNESS WARNING: static build failed, falling back" \
         "to a DYNAMIC build (labelled; it will not run in the" \
         "initramfs without a loader/libc, so QEMU will fail)"
    "$CC" -O2 -Wall -Wextra -o "$BUILD_DIR/nixdrv_test" \
        "$TEST_DIR/nixdrv_test.c" || fail "test build failed entirely"
    echo "NIXDRV-HARNESS dynamic fallback build OK (NOT static)"
fi

# ---- 2. locate / extract busybox ------------------------------------
BUSYBOX_BIN=""
if [ -n "${BUSYBOX:-}" ]; then
    case "$BUSYBOX" in
        *.deb)
            rm -rf "$BUILD_DIR/busybox-extract"
            mkdir -p "$BUILD_DIR/busybox-extract"
            dpkg-deb -x "$BUSYBOX" "$BUILD_DIR/busybox-extract" \
                || fail "dpkg-deb -x $BUSYBOX failed"
            ;;
        *)
            [ -f "$BUSYBOX" ] || fail "BUSYBOX=$BUSYBOX not found"
            BUSYBOX_BIN=$BUSYBOX
            ;;
    esac
else
    # Default: the busybox-static deb in the kernel toolchain tree.
    set -- "$HOME"/workspace/toolchains/kernel-6.8/debs/busybox-static_*.deb
    [ -f "$1" ] || fail "no busybox-static deb found (set BUSYBOX=...)"
    rm -rf "$BUILD_DIR/busybox-extract"
    mkdir -p "$BUILD_DIR/busybox-extract"
    dpkg-deb -x "$1" "$BUILD_DIR/busybox-extract" \
        || fail "dpkg-deb -x $1 failed"
fi
if [ -z "$BUSYBOX_BIN" ]; then
    for cand in "$BUILD_DIR/busybox-extract/usr/bin/busybox" \
                "$BUILD_DIR/busybox-extract/bin/busybox"; do
        if [ -f "$cand" ]; then
            BUSYBOX_BIN=$cand
            break
        fi
    done
fi
[ -n "$BUSYBOX_BIN" ] && [ -f "$BUSYBOX_BIN" ] \
    || fail "busybox binary not found after extraction"
echo "NIXDRV-HARNESS busybox: $BUSYBOX_BIN"

# ---- 3. module presence ----------------------------------------------
HAVE_KO=1
if [ ! -f "$KO" ]; then
    HAVE_KO=0
    if [ "$DRY_RUN" = "1" ]; then
        echo "NIXDRV-HARNESS WARNING: no .ko at $KO;" \
             "DRY_RUN assembly without module (labelled)"
    else
        fail "module not found: $KO (pass KO=... or as \$1, or DRY_RUN=1)"
    fi
fi

# ---- 4. assemble initramfs -------------------------------------------
case "$ROOT" in
    */build/initramfs-root) ;;
    *) fail "refusing to clean unexpected ROOT=$ROOT" ;;
esac
rm -rf "$ROOT"
mkdir -p "$ROOT/bin" "$ROOT/sbin" "$ROOT/proc" "$ROOT/sys" \
         "$ROOT/dev" "$ROOT/etc" "$ROOT/tmp" || fail "mkdir staging"

cp "$BUSYBOX_BIN" "$ROOT/bin/busybox" || fail "cp busybox"
chmod +x "$ROOT/bin/busybox"
# Applets init.sh / the guest shell need, as symlinks to busybox.
for app in sh mount umount insmod rmmod lsmod dmesg poweroff reboot \
           echo cat grep awk ls mknod mkdir sleep sync ps kill \
           chmod ln cp mv rm; do
    ln -s busybox "$ROOT/bin/$app"
done
ln -s ../bin/busybox "$ROOT/sbin/init" 2>/dev/null || true

cp "$TEST_DIR/init.sh" "$ROOT/init" || fail "cp init.sh"
chmod +x "$ROOT/init"
cp "$BUILD_DIR/nixdrv_test" "$ROOT/nixdrv_test" || fail "cp test"
chmod +x "$ROOT/nixdrv_test"
if [ "$HAVE_KO" = "1" ]; then
    cp "$KO" "$ROOT/nixdrv.ko" || fail "cp $KO"
    echo "NIXDRV-HARNESS module: $KO"
fi

INITRD="$BUILD_DIR/initramfs.cpio.gz"
if command -v cpio >/dev/null 2>&1; then
    (cd "$ROOT" && find . -print0 | cpio --null -o --format=newc \
        --quiet) | gzip -9 > "$INITRD" || fail "cpio (system) failed"
elif "$BUSYBOX_BIN" cpio --help >/dev/null 2>&1; then
    (cd "$ROOT" && find . | "$BUSYBOX_BIN" cpio -o -H newc) \
        2>/dev/null | gzip -9 > "$INITRD" || fail "cpio (busybox) failed"
else
    fail "no cpio available (system or busybox applet)"
fi
[ -s "$INITRD" ] || fail "initramfs is empty: $INITRD"
echo "NIXDRV-HARNESS initramfs: $INITRD ($(wc -c < "$INITRD") bytes)"

if [ "$DRY_RUN" = "1" ]; then
    echo "NIXDRV-HARNESS DRY_RUN complete (test built, initramfs" \
         "assembled, QEMU not booted; have_ko=$HAVE_KO)"
    exit 0
fi

# ---- 5. boot QEMU ------------------------------------------------------
[ -f "$KERNEL" ] || fail "kernel not found: $KERNEL (set KERNEL=...)"
[ -f "$QEMU" ] || fail "qemu not found: $QEMU (set QEMU=...)"

# The extracted QEMU needs its libraries and firmware/share dirs.
LD_LIBRARY_PATH="$HOME/workspace/qemu-local/usr/lib/x86_64-linux-gnu:$HOME/workspace/toolchains/kernel-6.8/root/lib/x86_64-linux-gnu:$HOME/workspace/toolchains/kernel-6.8/root/usr/lib/x86_64-linux-gnu${LD_LIBRARY_PATH:+:$LD_LIBRARY_PATH}"
export LD_LIBRARY_PATH

QEMU_MODULE_DIR=${QEMU_MODULE_DIR:-"$HOME/workspace/toolchains/kernel-6.8/root/usr/lib/x86_64-linux-gnu/qemu"}
export QEMU_MODULE_DIR
set -- -m 512 -nographic -no-reboot -nic none -vga none \
    -kernel "$KERNEL" -initrd "$INITRD" \
    -append "console=ttyS0 earlyprintk=serial panic=-1 loglevel=7"
for share in "$HOME/workspace/toolchains/kernel-6.8/root/usr/share/qemu" \
             "$HOME/workspace/qemu-local/usr/share/qemu" \
             "$HOME/workspace/qemu-local/usr/share/seabios"; do
    if [ -d "$share" ]; then
        set -- "$@" -L "$share"
    fi
done

LOG="$BUILD_DIR/qemu.log"
echo "NIXDRV-HARNESS booting QEMU (timeout ${TIMEOUT}s), log: $LOG"
echo "NIXDRV-HARNESS qemu: $QEMU $*"
timeout "$TIMEOUT" "$QEMU" "$@" > "$LOG" 2>&1
qemu_rc=$?
echo "NIXDRV-HARNESS qemu exit: $qemu_rc"
cat "$LOG"

# ---- 6. verdict from serial markers ------------------------------------
passes=$(grep -c "NIXDRV-TEST PASS" "$LOG" || true)
fails=$(grep -c "NIXDRV-TEST FAIL" "$LOG" || true)
done_seen=$(grep -c "NIXDRV-QEMU-DONE" "$LOG" || true)
echo "NIXDRV-HARNESS markers: test_pass=$passes test_fail=$fails" \
     "done=$done_seen qemu_rc=$qemu_rc"
if [ "$passes" -ge 2 ] && [ "$fails" -eq 0 ] && [ "$done_seen" -ge 1 ]; then
    echo "NIXDRV-HARNESS PASS"
    exit 0
fi
echo "NIXDRV-HARNESS FAIL (see $LOG)"
exit 1
