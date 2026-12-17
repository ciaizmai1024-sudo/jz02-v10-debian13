#!/usr/bin/env python3
"""Check early boot driver config in the upstream kernel; no device access."""
import gzip
from pathlib import Path
import sys

vmlinuz = Path(sys.argv[1]).read_bytes()
if vmlinuz.startswith(b"\x1f\x8b"):
    vmlinuz = gzip.decompress(vmlinuz)
start = vmlinuz.find(b"IKCFG_ST")
end = vmlinuz.find(b"IKCFG_ED", start+8) if start >= 0 else -1
if start < 0 or end < 0:
    sys.exit("kernel embedded config not found; do not mark built-in checks PASS")
config = set(gzip.decompress(vmlinuz[start+8:end]).decode("ascii").splitlines())
required = ("ARM64", "EFI_PARTITION", "MMC", "MMC_BLOCK", "MMC_SDHCI", "MMC_SDHCI_MSM", "EXT4_FS")
missing = [f"CONFIG_{name}" for name in required if f"CONFIG_{name}=y" not in config]
if missing:
    sys.exit("not built into the kernel, initramfs would be required: " + ", ".join(missing))
for name in required:
    print(f"CONFIG_{name}=y")
