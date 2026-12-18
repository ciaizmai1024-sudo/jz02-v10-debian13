#!/bin/bash
# For QEMU only. Never install this module on the stick.
set -euo pipefail
cd "$(dirname "$0")/.."
export ARCH=arm CROSS_COMPILE=arm-none-eabi- PATH=$PWD/../../tools/usr/bin:$PATH BISON_PKGDATADIR=$PWD/../../tools/usr/share/bison
mkdir -p test/dummy test/extra
cp src/drivers/usb/gadget/udc/dummy_hcd.c test/dummy/
printf 'obj-m := dummy_hcd.o\n' >test/dummy/Makefile
make -C src modules_prepare
cp src/vmlinux.symvers src/Module.symvers
make -C src M="$PWD/test/dummy" modules
cp test/dummy/dummy_hcd.ko test/extra/
