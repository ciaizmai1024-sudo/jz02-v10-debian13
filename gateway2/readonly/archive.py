"""Append an independent newc initramfs with the alternate JZ02 entry point."""
import gzip
import stat
import struct
from pathlib import Path

def archive(busybox):
    if busybox[:7] != b'\x7fELF\x01\x01\x01' or len(busybox) < 52:
        raise ValueError('requires little-endian ELF32 ARM static BusyBox')
    _, machine = struct.unpack_from('<HH', busybox, 16)
    flags = struct.unpack_from('<I', busybox, 36)[0]
    ph = struct.unpack_from('<I', busybox, 28)[0]
    stride, count = struct.unpack_from('<HH', busybox, 42)
    if machine != 40 or not flags & 0x400 or stride != 32 or not count or ph + stride*count > len(busybox):
        raise ValueError('requires ARM hard-float static BusyBox')
    kinds = [struct.unpack_from('<I', busybox, ph + i*stride)[0] for i in range(count)]
    if 3 in kinds or 1 not in kinds:
        raise ValueError('dynamic or invalid BusyBox')
    here = Path(__file__).resolve().parent
    files = [
        ('jz02-ro', stat.S_IFDIR | 0o755, b''),
        ('jz02-ro/busybox', stat.S_IFREG | 0o755, busybox),
        ('jz02-ro/init', stat.S_IFREG | 0o755, (here / 'init.sh').read_bytes()),
        ('jz02-ro/boot-guards.sh', stat.S_IFREG | 0o644, (here / 'boot-guards.sh').read_bytes()),
        ('jz02-ro/boot-select.sh', stat.S_IFREG | 0o644, (here / 'boot-select.sh').read_bytes()),
        ('TRAILER!!!', 0, b''),
    ]
    out = bytearray()
    for ino, (name, mode, data) in enumerate(files, 1):
        n = name.encode() + b'\0'
        fields = (ino, mode, 0, 0, 2 if stat.S_ISDIR(mode) else 1, 0, len(data), 0, 0, 0, 0, len(n), 0)
        out.extend(b'070701' + ''.join(f'{v:08x}' for v in fields).encode() + n)
        out.extend(bytes(-len(out) % 4))
        out.extend(data)
        out.extend(bytes(-len(out) % 4))
    return gzip.compress(out, mtime=0)

def add_overlay_init(old, busybox):
    return old + bytes(-len(old) % 4) + archive(busybox)
