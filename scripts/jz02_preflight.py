#!/usr/bin/env python3
"""Read-only preflight for JZ02 partition capacity; never accesses hardware."""
import argparse
from pathlib import Path
import stat
import struct

from jz02_gpt import inspect, require, SECTOR

SPARSE_HEADER = struct.Struct("<IHHHHIIII")
CHUNK_HEADER = struct.Struct("<HHII")


def sparse_bytes(path):
    with path.open("rb") as f:
        length = f.seek(0, 2)
        f.seek(0)
        require(length >= SPARSE_HEADER.size, "truncated sparse header")
        magic, major, minor, file_header, chunk_header, block, nblocks, nchunks, _ = SPARSE_HEADER.unpack(f.read(SPARSE_HEADER.size))
        require((magic, major, minor) == (0xED26FF3A, 1, 0), "not sparse v1.0")
        require(file_header == SPARSE_HEADER.size and chunk_header == CHUNK_HEADER.size, "unsupported sparse header sizes")
        require(block > 0 and block % SECTOR == 0 and nblocks > 0 and nchunks > 0,
                "invalid sparse block/chunk count")
        require(nchunks <= (length-file_header)//chunk_header, "chunk headers exceed file length")
        actual_blocks = 0
        for _ in range(nchunks):
            raw = f.read(chunk_header)
            require(len(raw) == chunk_header, "truncated chunk header")
            tag, _, span, total = CHUNK_HEADER.unpack(raw)
            payload = {0xCAC1: span*block, 0xCAC2: 4, 0xCAC3: 0, 0xCAC4: 4}.get(tag)
            require(payload is not None and total == chunk_header + payload, "invalid sparse chunk size or tag")
            require((span == 0) == (tag == 0xCAC4), "invalid block count for sparse chunk type")
            require(f.tell()+payload <= length, "truncated sparse chunk payload")
            f.seek(payload, 1)
            actual_blocks += span
            require(actual_blocks <= nblocks, "sparse chunks exceed declared expansion")
        require(f.tell() == length and actual_blocks == nblocks, "trailing data or sparse expansion mismatch")
        return nblocks * block


def regular_path(path):
    require(stat.S_ISREG(path.lstat().st_mode), f"expected a regular file: {path}")
    return path


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("original", type=Path)
    p.add_argument("--boot", type=Path, required=True)
    p.add_argument("--rootfs", type=Path, required=True)
    a = p.parse_args()
    try:
        with regular_path(a.original).open("rb") as f:
            parts = inspect(f)[5]
        boot = parts["boot"][1]
        data = parts["userdata"][1]
        expected = [
            ("boot", regular_path(a.boot), (boot[3]-boot[2]+1)*SECTOR),
            # Use the original userdata length as a conservative bound, not hypothetical free space.
            ("rootfs candidate in userdata", regular_path(a.rootfs), (data[3]-data[2]+1)*SECTOR),
        ]
        for label, path, capacity in expected:
            expanded = sparse_bytes(path)
            require(expanded <= capacity, f"{label}: expands to {expanded} bytes, capacity {capacity} bytes")
            print(f"{label}: {expanded}/{capacity} bytes (capacity only)")
    except (OSError, ValueError) as e:
        p.exit(1, f"preflight: {e}\n")


if __name__ == "__main__":
    main()
