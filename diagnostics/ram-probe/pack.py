#!/usr/bin/env python3
"""Create a deterministic, root-owned Linux initramfs without root or mknod."""
import gzip
from pathlib import Path
import stat
import struct
import sys


def pack(program):
    archive = bytearray()
    entries = (
        ("dev", stat.S_IFDIR | 0o755, 0, 0, b""),
        ("dev/console", stat.S_IFCHR | 0o600, 5, 1, b""),
        ("dev/kmsg", stat.S_IFCHR | 0o200, 1, 11, b""),
        ("init", stat.S_IFREG | 0o755, 0, 0, program),
        ("TRAILER!!!", 0, 0, 0, b""),
    )
    for inode, (name, mode, major, minor, payload) in enumerate(entries, 1):
        name_bytes = name.encode("ascii") + b"\0"
        fields = (inode, mode, 0, 0, 1, 0, len(payload), 0, 0, major, minor, len(name_bytes), 0)
        archive.extend(b"070701" + b"".join(f"{field:08x}".encode("ascii") for field in fields))
        archive.extend(name_bytes)
        archive.extend(b"\0" * (-len(archive) % 4))
        archive.extend(payload)
        archive.extend(b"\0" * (-len(archive) % 4))
    return gzip.compress(archive, mtime=0)


if __name__ == "__main__":
    program = Path(sys.argv[1]).read_bytes()
    if program[:6] != b"\x7fELF\x02\x01" or struct.unpack_from("<HH", program, 16) != (2, 183):
        sys.exit("expected an AArch64 ET_EXEC ELF")
    Path(sys.argv[2]).write_bytes(pack(program))
