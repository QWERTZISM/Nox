#!/bin/sh
# init.sh - initramfs /init for the nixdrv QEMU harness (item18).
# Installed as /init by run_qemu.sh. Loads /nixdrv.ko, runs
# /nixdrv_test, unloads, reloads (fresh module state), runs the test
# again, dumps nixdrv dmesg lines, prints NIXDRV-QEMU-DONE, powers off.
# Busybox sh; invoked by the kernel, so no +x bit is relied on beyond
# what run_qemu.sh sets on the staged copy.

echo "NIXDRV-INIT-START"

mount -t proc proc /proc
mount -t sysfs sysfs /sys
mount -t devtmpfs devtmpfs /dev

# /dev/console is provided by the kernel for init; make sure the
# standard fds are usable even if devtmpfs hid them.
[ -e /dev/console ] || mknod /dev/console c 5 1

run_cycle() {
    # $1 = cycle number (1 or 2)
    echo "NIXDRV-CYCLE-$1-INSMOD"
    if insmod /nixdrv.ko; then
        echo "NIXDRV-INSMOD-$1-OK"
    else
        echo "NIXDRV-INSMOD-$1-FAIL"
        return 1
    fi

    # devtmpfs normally creates /dev/nixdrv for a miscdevice; if it
    # did not, create it from the minor number in /proc/misc.
    if [ ! -e /dev/nixdrv ]; then
        minor=$(awk '$2 == "nixdrv" { print $1 }' /proc/misc)
        if [ -n "$minor" ]; then
            mknod /dev/nixdrv c 10 "$minor"
            echo "NIXDRV-MKNOD minor=$minor"
        else
            echo "NIXDRV-NODEV no /dev/nixdrv and no /proc/misc entry"
        fi
    fi
    ls -l /dev/nixdrv /proc/nixdrv 2>&1

    echo "NIXDRV-RUN-$1-START"
    /nixdrv_test
    rc=$?
    echo "NIXDRV-RUN-$1-EXIT:$rc"

    if rmmod nixdrv; then
        echo "NIXDRV-RMMOD-$1-OK"
    else
        echo "NIXDRV-RMMOD-$1-FAIL"
    fi
    return $rc
}

run_cycle 1
rc1=$?
# Second cycle runs against a freshly loaded module: state must have
# reset, and the test (which CLEARs first and expects GET_OPENS>=1)
# must pass again from scratch.
run_cycle 2
rc2=$?

echo "NIXDRV-DMESG-START"
dmesg | grep -i nixdrv
echo "NIXDRV-DMESG-END"
echo "NIXDRV-CYCLES rc1=$rc1 rc2=$rc2"
echo "NIXDRV-QEMU-DONE"

# Flush serial output before powering off.
sync
poweroff -f
# Fallbacks if busybox poweroff did not take effect in the guest.
echo o > /proc/sysrq-trigger
while true; do sleep 3600; done
