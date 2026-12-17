#!/usr/bin/env python3
"""Offline test: check the archive and run only its static PID 1 in QEMU user mode."""
import gzip
from pathlib import Path
import subprocess
import sys
import tempfile

out = Path(sys.argv[1]).resolve()
subprocess.run(["sha256sum", "-c", "SHA256SUMS"], cwd=out, check=True)
data = gzip.decompress((out / "initramfs.cpio.gz").read_bytes())
entries = {}
start = 0
while start < len(data):
    assert data[start:start + 6] == b"070701"
    h = [int(data[i:i + 8], 16) for i in range(start + 6, start + 110, 8)]
    pos = start + 110
    name = data[pos:pos + h[11] - 1].decode()
    assert data[pos + h[11] - 1] == 0
    pos = (pos + h[11] + 3) & ~3
    assert name not in entries and h[2:4] == [0, 0] and pos + h[6] <= len(data)
    entries[name] = (h, data[pos:pos + h[6]])
    start = (pos + h[6] + 3) & ~3
assert list(entries) == ["dev", "dev/console", "dev/kmsg", "init", "TRAILER!!!"]
assert entries["dev/console"][0][9:11] == [5, 1]
assert entries["dev/kmsg"][0][9:11] == [1, 11]
assert entries["init"][0][1] == 0o100755
with tempfile.TemporaryDirectory() as tmp:
    init = Path(tmp) / "init"
    init.write_bytes(entries["init"][1])
    init.chmod(0o755)
    assert "INTERP" not in subprocess.check_output(["readelf", "-l", str(init)], text=True)
    try:
        subprocess.run(["qemu-aarch64", str(init)], capture_output=True, check=True, timeout=1)
    except subprocess.TimeoutExpired as exc:
        assert exc.stdout == b"JZ02V10_RAM_PROBE: INIT_OK (no storage mounted)\n", exc.stdout
    else:
        raise AssertionError("init must remain alive")
print("PASS: newc archive and AArch64 PID 1 marker in QEMU user mode (kernel not booted)")
