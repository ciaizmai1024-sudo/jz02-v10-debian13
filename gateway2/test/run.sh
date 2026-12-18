#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")"
umask 077
export LD_LIBRARY_PATH=$PWD/../../tools/usr/lib/x86_64-linux-gnu
mode=${1:-ncm}
case $mode in lte|ncm|ecm|rndis|win7) ;; *) exit 2;; esac
printf '%s\n' "$mode" >extra/mode
arm-linux-gnueabi-gcc -static -O2 osdesc.c -o extra/osdesc
cp ../zram-start ../usb-net ../usb-lan ../panel check lease extra/
if [[ $mode == lte ]]; then
 cp ../lte/*.deb ../lte/SHA256SUMS ../jz02-lte extra/
 cp lte-check extra/check
fi
chmod +x extra/{zram-start,usb-net,usb-lan,panel,check,lease}
truncate -s 120M extra.raw
mkfs.ext4 -q -F -d extra extra.raw
printf '%s\n' 'dir /dev 755 0 0' 'dir /sys 755 0 0' 'dir /proc 755 0 0' 'dir /bin 755 0 0' 'dir /root 755 0 0' 'nod /dev/console 600 0 0 c 5 1' 'file /bin/busybox ../../../armhf/busy/usr/bin/busybox 755 0 0' 'slink /bin/sh busybox 777 0 0' 'file /init init 755 0 0' >init.list
../src/usr/gen_init_cpio init.list | gzip -n >init.gz
# No network adapter, no passthrough, no writes to the Debian base image.
timeout 105 ../../tools/usr/bin/qemu-system-arm -machine virt -cpu cortex-a15 -smp 2 -m 388M -nodefaults -display none -serial stdio -nic none -no-reboot -kernel ../out/zImage -initrd init.gz -append 'console=ttyAMA0 rdinit=/init panic=1 loglevel=4' -drive if=none,id=base,file=../../debian.raw,format=raw,snapshot=on -device virtio-blk-device,drive=base -drive if=none,id=extra,file=extra.raw,format=raw,readonly=on -device virtio-blk-device,drive=extra | tee "$mode.log"
grep -q 'GATEWAY_TEST_PASS' "$mode.log"
