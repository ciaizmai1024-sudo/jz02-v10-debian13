#!/bin/bash
set -euo pipefail
umask 077
cd "$(dirname "$0")"
G=$PWD
export PATH=$G/../../tools/usr/bin:$PATH BISON_PKGDATADIR=$G/../../tools/usr/share/bison ARCH=arm CROSS_COMPILE=arm-none-eabi-
export KBUILD_BUILD_USER=jz02 KBUILD_BUILD_HOST=gateway KBUILD_BUILD_VERSION=1 KBUILD_BUILD_TIMESTAMP='2026-12-18 00:00:00 UTC'
case ${1:-} in
  ''|config) src=src; ready=ready; output=out; pack_args=(); suffix=-jz02-gw2 ;;
  poweroff-trial) src=src-poweroff-trial; ready=ready-poweroff-trial
    output=out/poweroff-trial; pack_args=(--poweroff-trial); suffix=-jz02-gw2-pon-test ;;
  *) echo 'Usage: build.sh [config|poweroff-trial]' >&2; exit 2 ;;
esac
out="$G/$output"
mkdir -p "$out"
if [[ ! -f $ready ]]; then
  [[ ! -e $src ]] || { echo "Move incomplete $src away before retrying" >&2; exit 1; }
  cp -a --reflink=auto ../linux "$src"
  make -C "$src" mrproper
  touch "$ready"
fi
cd "$src"
[[ $(make -s kernelversion) == 6.12.117 ]]
if [[ ${1:-} == poweroff-trial ]]; then
  # Reset this one driver from the same input tree on every build, then apply exactly once.
  cp ../../linux/drivers/input/misc/pm8941-pwrkey.c drivers/input/misc/
  patch --batch --forward --fuzz=0 -p1 < ../patches/pm8916-jz02-usb-poweroff.patch
fi
cp ../jz02-wfi.c drivers/cpuidle/
line='obj-$(CONFIG_CPU_IDLE) += jz02-wfi.o'
grep -Fqx "$line" drivers/cpuidle/Makefile || printf '\n%s\n' "$line" >>drivers/cpuidle/Makefile
cp ../base.config .config
args=()
for k in $(<../features); do args+=(-e "$k"); done
for k in LOCALVERSION_AUTO CPU_FREQ_DEFAULT_GOV_POWERSAVE ARM_CPUIDLE ARM_PSCI_CPUIDLE ARM_QCOM_SPM_CPUIDLE ZRAM_WRITEBACK ZSWAP; do args+=(-d "$k"); done
scripts/config "${args[@]}" --set-str LOCALVERSION "$suffix"
make olddefconfig
cp .config "$out/kernel.config"
scripts/diffconfig ../base.config .config >"$out/diffconfig"
fail=0
for k in $(<../features); do grep -Fxq "CONFIG_$k=y" .config || { echo "not built-in: $k"; fail=1; }; done
for k in ARM_CPUIDLE ARM_PSCI_CPUIDLE ARM_QCOM_SPM_CPUIDLE ZRAM_WRITEBACK ZSWAP; do ! grep -Eq "^CONFIG_$k=[ym]" .config || exit 1; done
[[ $fail == 0 ]]
gcc -I scripts/include -I scripts/kconfig ../audit.c scripts/kconfig/{confdata,expr,lexer.lex,menu,parser.tab,preprocess,symbol,util}.o -o "$out/audit"
SRCARCH=arm srctree=. CC=arm-none-eabi-gcc LD=arm-none-eabi-ld HOSTCC=gcc HOSTCXX=g++ KERNELVERSION=6.12.117 RUSTC=rustc BINDGEN=bindgen PAHOLE=pahole CC_VERSION_TEXT="$(arm-none-eabi-gcc --version | head -1)" "$out/audit" <../features >"$out/dependencies.tsv"
[[ ${1:-} != config ]] || exit 0
make -j"${JOBS:-10}" zImage
cmp .config "$out/kernel.config"
grep -qw pm8941_reboot_notify System.map
grep -qw do_msm_poweroff System.map
cp arch/arm/boot/zImage System.map "$out/"
cd ..
python3 pack.py "${pack_args[@]}"
