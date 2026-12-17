#!/usr/bin/env bash
set -euo pipefail
[[ $# == 2 ]] || { echo 'usage: build.sh PINNED_KERNEL.apk NEW_OUTPUT_DIR' >&2; exit 2; }
kernel=$(realpath -- "$1")
out=$(realpath -m -- "$2")
cd -- "$(dirname -- "$0")/../.."
printf '%s  %s\n' 8166387eaca9189ff923e635857afb272886b433925a1a7a172d4ed2bab4baa9 "$kernel" | sha256sum -c
work=$(mktemp -d)
trap 'rm -rf -- "$work"' EXIT
scripts/jz02_reference_dtb.sh "$work/dtb"
aarch64-linux-gnu-as diagnostics/ram-probe/init.S -o "$work/init.o"
aarch64-linux-gnu-ld -static -s -o "$work/init" "$work/init.o"
mkdir -- "$out"
mkdir -- "$out/extlinux"
tar --ignore-zeros --warning=no-unknown-keyword -xzf "$kernel" -O boot/vmlinuz > "$out/vmlinuz"
python3 diagnostics/ram-probe/pack.py "$work/init" "$out/initramfs.cpio.gz"
dtb="$out/jz02-v10-ram-probe.dtb"
cp -- "$work/dtb/msm8916-jz02-v10.OFFLINE.dtb" "$dtb"
# The probe has no persistent Linux root and does not start storage or radio drivers.
mapfile -t disabled < <(fdtget -l "$dtb" /soc@0 | grep -E '^(mmc|remoteproc)@')
[[ ${#disabled[@]} == 4 ]]
for node in "${disabled[@]}"; do
    fdtput -t s "$dtb" "/soc@0/$node" status disabled
    [[ $(fdtget -t s "$dtb" "/soc@0/$node" status) == disabled ]]
done
[[ $(fdtget -t s "$dtb" /aliases serial0) == /soc@0/serial@78b0000 ]]
# Remove any inherited bootargs; only the explicitly supplied probe arguments apply.
if fdtget "$dtb" /chosen bootargs >/dev/null 2>&1; then
    fdtput -d "$dtb" /chosen bootargs
fi
cat > "$out/extlinux/extlinux.conf" <<'CONF'
default ram-probe
label ram-probe
    linux /vmlinuz
    initrd /initramfs.cpio.gz
    fdt /jz02-v10-ram-probe.dtb
    append console=ttyMSM0,115200 rdinit=/init panic=0
CONF
cp -- diagnostics/ram-probe/README.md "$out/DO-NOT-FLASH.md"
(cd "$out"; sha256sum -- vmlinuz initramfs.cpio.gz jz02-v10-ram-probe.dtb extlinux/extlinux.conf DO-NOT-FLASH.md > SHA256SUMS; sha256sum -c SHA256SUMS)
