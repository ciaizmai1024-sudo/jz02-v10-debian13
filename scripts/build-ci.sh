#!/usr/bin/env bash
# Firmware staging only. No hardware, fastboot, EDL or factory partitions.
set -euo pipefail
umask 077
[[ $# == 1 ]] || { echo "usage: $0 new-output-dir" >&2; exit 2; }
out=$(realpath -m -- "$1")
[[ $EUID == 0 ]] || { echo "Run as root on an isolated build host to preserve Debian ownership." >&2; exit 1; }
cd -- "$(dirname -- "$0")/.."
root=$(pwd)
for p in docker fdtget fdtput dtc mke2fs e2fsck img2simg simg2img curl zstd; do command -v "$p" >/dev/null; done
[[ -f src/gt/source/CMakeLists.txt && -f src/libusbgx/configure.ac ]] || { echo "Run git submodule update --init --recursive first" >&2; exit 1; }
mkdir -- "$out"
work=$(mktemp -d)
container=
cleanup() {
    if [[ -n "$container" ]]; then docker rm "$container" >/dev/null; fi
    rm -rf -- "$work"
}
trap cleanup EXIT
image="jz02-offline:$(git rev-parse --short HEAD)"
docker build --pull --platform linux/arm64 -t "$image" .
container=$(docker create --platform linux/arm64 "$image")
mkdir -p "$work/root" "$work/kernel" "$work/boot/extlinux" "$work/boot/dtbs/qcom"
docker export "$container" | tar --numeric-owner -x -C "$work/root"
test -x "$work/root/usr/bin/gt"
test -x "$work/root/usr/lib/systemd/systemd"
grep -Fxq VERSION_CODENAME=trixie "$work/root/usr/lib/os-release"
docker image inspect --format='image={{.Id}} architecture={{.Architecture}}' "$image" > "$out/BUILD.txt"
docker run --rm --platform linux/arm64 --entrypoint dpkg-query "$image" -W > "$out/DEBIAN-PACKAGES.txt"
curl --fail --silent --show-error --location --retry 2 \
  https://mirror.postmarketos.org/postmarketos/v24.06/aarch64/linux-postmarketos-qcom-msm8916-6.6-r5.apk \
  -o "$work/kernel.apk"
printf '%s  %s\n' 8166387eaca9189ff923e635857afb272886b433925a1a7a172d4ed2bab4baa9 "$work/kernel.apk" | sha256sum -c
tar --ignore-zeros --warning=no-unknown-keyword -xzf "$work/kernel.apk" \
    -C "$work/kernel" --exclude=.PKGINFO --exclude='.SIGN*'
python3 scripts/check-kernel-config.py "$work/kernel/boot/vmlinuz" > "$out/KERNEL-CONFIG-CHECK.txt"
cp -a "$work/kernel/lib/modules" "$work/root/usr/lib/"
cp -- "$work/kernel/boot/vmlinuz" "$work/boot/vmlinuz"
scripts/jz02_reference_dtb.sh "$work/dtb"
cp -- "$work/dtb/msm8916-jz02-v10.OFFLINE.dtb" "$work/boot/dtbs/qcom/"
cat > "$work/boot/extlinux/extlinux.conf" <<'EOF'
# Offline candidate. Not accepted by the factory bootloader as-is.
linux /vmlinuz
fdt /dtbs/qcom/msm8916-jz02-v10.OFFLINE.dtb
append root=PARTLABEL=userdata rootwait rw
EOF
for name in boot rootfs; do
    if [[ "$name" == boot ]]; then
        tree="$work/boot"; bytes=16777216; fs=ext2
        features=(-O none)
    else
        tree="$work/root"; bytes=$((2632384000 / 4096 * 4096)); fs=ext4
        features=()
    fi
    truncate -s "$bytes" "$work/$name.raw"
    mke2fs -q -F -t "$fs" "${features[@]}" -b 4096 -d "$tree" "$work/$name.raw"
    e2fsck -fn "$work/$name.raw"
    img2simg "$work/$name.raw" "$work/$name.sparse"
    simg2img "$work/$name.sparse" "$work/$name.readback"
    cmp "$work/$name.raw" "$work/$name.readback"
    e2fsck -fn "$work/$name.readback"
    PYTHONPATH="$root/scripts" python3 - "$work/$name.sparse" "$bytes" <<'PY'
from pathlib import Path
import sys
from jz02_preflight import sparse_bytes
assert sparse_bytes(Path(sys.argv[1])) == int(sys.argv[2])
PY
    zstd -q -T2 -6 "$work/$name.sparse" -o "$out/$name.OFFLINE.sparse.zst"
    rm -- "$work/$name.raw" "$work/$name.sparse" "$work/$name.readback"
done
printf '%s\n' 'ENGINEERING ONLY. DO NOT FLASH. No stock GPT, boot chain, modem credentials, or activation keys included.' > "$out/DO-NOT-FLASH.txt"
(cd "$out"; sha256sum -- *.zst BUILD.txt DEBIAN-PACKAGES.txt KERNEL-CONFIG-CHECK.txt DO-NOT-FLASH.txt > SHA256SUMS; sha256sum -c SHA256SUMS)
