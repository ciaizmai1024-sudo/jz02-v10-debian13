#!/usr/bin/env bash
# Offline image builder. Accepts a verified factory geometry report, not a device path.
set -euo pipefail
umask 077
[[ $# == 4 ]] || { echo "usage: $0 factory-gpt.json prepared-boot-dir prepared-root-dir new-output-dir" >&2; exit 2; }
script_dir=$(cd -- "$(dirname -- "$0")" && pwd)
geometry=$1
boot_tree=$2
root_tree=$3
output=$4
for tool in mke2fs e2fsck img2simg simg2img python3; do command -v "$tool" >/dev/null; done
[[ -f "$geometry" && -d "$boot_tree" && -d "$root_tree" ]]
[[ -s "$boot_tree/vmlinuz" && -s "$boot_tree/extlinux/extlinux.conf" ]]
[[ -f "$root_tree/etc/os-release" && -d "$root_tree/usr" ]]
grep -Fxq 'VERSION_CODENAME=trixie' "$root_tree/etc/os-release"
sizes=$(python3 - "$geometry" <<'PY'
import json, re, sys
p = json.load(open(sys.argv[1]))
if p["disk_bytes"] != 3875536896 or p["sectors"] != 7569408 or p["sector_size"] != 512:
    sys.exit("unexpected JZ02-V10 device geometry")
if not re.fullmatch("[0-9a-f]{64}", p.get("backup_sha256", "")):
    sys.exit("missing hash of the source backup")
for name in ("boot", "userdata"):
    a = p["partitions"][name]
    n = (a["end_lba"] - a["start_lba"] + 1) * 512
    if a["bytes"] != n or not 0 < n <= p["disk_bytes"]:
        sys.exit("invalid partition length")
    # Android sparse uses a 4KiB block; keep inside original partition bounds.
    print(n // 4096)
PY
)
mapfile -t blocks <<< "$sizes"
[[ ${#blocks[@]} == 2 ]]
# Use a fresh directory and hide final filenames until both readback tests pass.
mkdir -- "$output"
tmp=$(mktemp -d "$output/.build.XXXXXXXX")
trap 'rm -rf -- "$tmp"' EXIT
for item in boot rootfs; do
    if [[ "$item" == boot ]]; then
        tree=$boot_tree; count=${blocks[0]}; fs=ext2
    else
        tree=$root_tree; count=${blocks[1]}; fs=ext4
    fi
    truncate -s "$((count * 4096))" "$tmp/$item.raw"
    if [[ "$fs" == ext2 ]]; then
        # Match LK2nd's ext2 reader; avoid enabling ext4-only features.
        mke2fs -q -F -t ext2 -O none -b 4096 -d "$tree" "$tmp/$item.raw"
    else
        mke2fs -q -F -t ext4 -b 4096 -d "$tree" "$tmp/$item.raw"
    fi
    e2fsck -fn "$tmp/$item.raw"
    img2simg "$tmp/$item.raw" "$tmp/$item.sparse"
    simg2img "$tmp/$item.sparse" "$tmp/$item.roundtrip"
    e2fsck -fn "$tmp/$item.roundtrip"
    python3 - "$script_dir" "$tmp/$item.sparse" "$count" <<'PY'
from pathlib import Path
import sys
sys.path.insert(0, sys.argv[1])
from jz02_preflight import sparse_bytes
assert sparse_bytes(Path(sys.argv[2])) == int(sys.argv[3])*4096
PY
    rm -- "$tmp/$item.raw" "$tmp/$item.roundtrip"
done
# Candidate suffix emphasizes that this tests packaging, not device compatibility.
mv -- "$tmp/boot.sparse" "$output/boot.CANDIDATE.sparse"
mv -- "$tmp/rootfs.sparse" "$output/rootfs.CANDIDATE.sparse"
(cd -- "$output" && sha256sum -- boot.CANDIDATE.sparse rootfs.CANDIDATE.sparse > SHA256SUMS)
