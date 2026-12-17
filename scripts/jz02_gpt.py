#!/usr/bin/env python3
"""Read a complete JZ02-V10 user-area image, never a device or a partial dump."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import stat
import struct
import uuid
import zlib

SECTOR = 512
SECTORS = 7_569_408
DISK_BYTES = SECTOR * SECTORS
HEADER = struct.Struct("<8sIIIIQQQQ16sQIII")
ENTRY = struct.Struct("<16s16sQQQ72s")
PROTECTED = frozenset("fsc fsg modem modemst1 modemst2 persist sec".split())
REQUIRED = PROTECTED | {"boot", "aboot", "system", "userdata"}


def require(condition, message):
    if not condition:
        raise ValueError(message)


def read_at(f, offset, num):
    f.seek(offset)
    data = f.read(num)
    require(len(data) == num, "short read")
    return data


def crc(data):
    return zlib.crc32(data) & 0xffffffff


def header_at(f, lba, other):
    raw = read_at(f, SECTOR * lba, SECTOR)
    sig, ver, length, checksum, reserved, current, alternate, first, last, disk, table, n, size, entries_crc = HEADER.unpack_from(raw)
    require(sig == b"EFI PART" and ver == 0x10000 and length == HEADER.size and reserved == 0, "unsupported GPT header")
    require(crc(raw[:16] + bytes(4) + raw[20:length]) == checksum, "invalid GPT header CRC")
    require((current, alternate) == (lba, other), "wrong GPT header locations")
    require(disk != bytes(16), "missing GPT disk GUID")
    # Stock JZ02 can use a 3584-byte array (28 slots) with reserved padding.
    # Check exact declared array CRC and verify each array stays in its reserved region;
    # do not assume the 16 KiB standard array fills the entire region.
    require(size == ENTRY.size and 1 <= n <= 128, "unsupported GPT table format")
    require(34 <= first <= last <= SECTORS - 34, "invalid GPT usable bounds")
    array_blocks = (n * size + SECTOR - 1) // SECTOR
    if lba == 1:
        require(2 <= table and table + array_blocks <= first, "primary GPT array outside reserved region")
    else:
        require(last < table and table + array_blocks <= lba, "backup GPT array outside reserved region")
    entries = read_at(f, SECTOR * table, n * size)
    require(crc(entries) == entries_crc, "invalid GPT entries CRC")
    return first, last, disk, entries


def partition_map(entries, first, last):
    seen, guids = {}, set()
    for i, row in enumerate(ENTRY.iter_unpack(entries)):
        kind, guid, start, end, attrs, rawname = row
        if kind == bytes(16):
            continue
        name = rawname.decode("utf-16-le").split("\0", 1)[0]
        require(name and name not in seen and guid != bytes(16) and guid not in guids, "missing or duplicate partition label/GUID")
        require(first <= start <= end <= last, f"partition {name} outside usable bounds")
        guids.add(guid)
        seen[name] = (i, row)
    ranges = sorted((row[2], row[3]) for _, row in seen.values())
    require(all(a[1] < b[0] for a, b in zip(ranges, ranges[1:])), "overlapping GPT partitions")
    return seen


def inspect(f):
    s = os.fstat(f.fileno())
    require(stat.S_ISREG(s.st_mode) and s.st_size == DISK_BYTES, f"need a regular complete {DISK_BYTES}-byte raw backup, found {s.st_size} bytes")
    mbr = read_at(f, 0, SECTOR)
    require(mbr[510:512] == b"\x55\xaa" and mbr[450] == 0xee, "invalid protective MBR")
    start, count = struct.unpack_from("<II", mbr, 454)
    # This stock image uses a saturated protective extent even below 2 TiB.
    # The exact disk size comes independently from fstat and both GPT headers.
    require(start == 1 and count in (SECTORS - 1, 0xffffffff),
            "protective MBR does not describe this disk")
    require(all(mbr[i + 4] == 0 for i in (462, 478, 494)), "hybrid MBR not supported")
    primary = header_at(f, 1, SECTORS - 1)
    require(primary == header_at(f, SECTORS - 1, 1), "primary and backup GPT disagree")
    first, last, disk, entries = primary
    partitions = partition_map(entries, first, last)
    require(REQUIRED <= partitions.keys(), "missing expected JZ02 partition labels: " + ", ".join(sorted(REQUIRED - partitions.keys())))
    return mbr, first, last, disk, entries, partitions


def digest_range(f, offset, length, out=None):
    f.seek(offset)
    h = hashlib.sha256()
    while length:
        data = f.read(min(length, 1024 * 1024))
        require(data, "short read while hashing")
        h.update(data)
        if out is not None:
            out.write(data)
        length -= len(data)
    return h.hexdigest()


def report(f):
    _, first, last, disk, _, parts = inspect(f)
    result = {
        "sector_size": SECTOR, "disk_bytes": DISK_BYTES, "sectors": SECTORS,
        "first_usable": first, "last_usable": last, "disk_guid": str(uuid.UUID(bytes_le=disk)),
        "partitions": {},
    }
    for name, (_, (kind, guid, start, end, attrs, _)) in parts.items():
        size = (end - start + 1) * SECTOR
        entry = dict(start_lba=start, end_lba=end, bytes=size, type_guid=str(uuid.UUID(bytes_le=kind)),
                     partition_guid=str(uuid.UUID(bytes_le=guid)), attributes=attrs)
        if name in PROTECTED:
            entry["sha256"] = digest_range(f, start * SECTOR, size)
        result["partitions"][name] = entry
    result["backup_sha256"] = digest_range(f, 0, DISK_BYTES)
    return result


def packed_header(cur, alt, first, last, disk, table, entries):
    raw = bytearray(SECTOR)
    HEADER.pack_into(raw, 0, b"EFI PART", 0x10000, HEADER.size, 0, 0, cur, alt,
                     first, last, disk, table, 128, ENTRY.size, crc(entries))
    struct.pack_into("<I", raw, 16, crc(raw[:HEADER.size]))
    return raw


def offline_layout(f, out):
    """Create a geometry-only disk image for offline tools; no partition payloads."""
    mbr, first, last, disk, entries, partitions = inspect(f)
    require(len(entries) == 128 * ENTRY.size,
            "offline rewrite not supported for compact factory GPT; leave stock GPT untouched")
    require("rootfs" not in partitions, "factory table already has rootfs")
    idx, (_, _, start, _, _, _) = partitions["userdata"]
    require(all(p[3] < start for name, (_, p) in partitions.items() if name != "userdata"),
            "userdata is not the physical tail; refuse to relocate any partition")
    last = SECTORS - 34
    updated = bytearray(entries)
    # Change only the existing final userdata entry; keep GUID, type, flags and start.
    struct.pack_into("<Q", updated, idx * ENTRY.size + 40, last)
    updated[idx * ENTRY.size + 56:(idx + 1) * ENTRY.size] = "rootfs".encode("utf-16-le").ljust(72, bytes(1))
    proposed = partition_map(updated, first, last)
    require(set(proposed) == (set(partitions) - {"userdata"}) | {"rootfs"}, "unexpected partition change")
    for name in partitions.keys() - {"userdata"}:
        require(proposed[name] == partitions[name], f"partition entry changed: {name}")
    out.truncate(DISK_BYTES)
    out.seek(0)
    out.write(mbr + packed_header(1, SECTORS - 1, first, last, disk, 2, updated) + updated)
    out.seek((SECTORS - 33) * SECTOR)
    out.write(updated + packed_header(SECTORS - 1, 1, first, last, disk, SECTORS - 33, updated))
    out.flush()
    expected = (first, last, disk, bytes(updated))
    require(header_at(out, 1, SECTORS - 1) == header_at(out, SECTORS - 1, 1) == expected,
            "output GPT failed round-trip")
    return {"start_lba": start, "end_lba": last, "bytes": (last-start+1)*SECTOR}



def export_protected(f, folder, reported):
    """Save the seven protected slices to a new private local directory only."""
    folder.mkdir(mode=0o700)
    made = []
    try:
        for name in sorted(PROTECTED):
            entry = reported["partitions"][name]
            path = folder / f"{name}.bin"
            fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
            made.append(path)
            with os.fdopen(fd, "wb") as out:
                actual = digest_range(f, entry["start_lba"] * SECTOR, entry["bytes"], out)
                require(actual == entry["sha256"] and out.tell() == entry["bytes"],
                        f"{name}: content or length changed")
        sums = folder / "SHA256SUMS"
        fd = os.open(sums, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        made.append(sums)
        with os.fdopen(fd, "w", encoding="ascii") as out:
            for name in sorted(PROTECTED):
                out.write(f'{reported["partitions"][name]["sha256"]}  {name}.bin\n')
    except (OSError, ValueError):
        for path in made:
            path.unlink()
        folder.rmdir()
        raise



def verify_reported_profile(report, profile):
    """Compare a report from raw CRC-checked GPT sectors to an EDL transcript."""
    for field in ("disk_bytes", "sector_size", "sectors"):
        require(report[field] == profile[field], f"reported layout mismatch: {field}")
    expected = profile["partitions"]
    actual = report["partitions"]
    require(expected.keys() == actual.keys(), "reported layout mismatch: partition names")
    for name, attrs in expected.items():
        for field in ("start_lba", "end_lba", "bytes", "partition_guid"):
            if field in attrs:
                require(attrs[field] == actual[name][field], f"reported layout mismatch: {name}.{field}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("backup", type=Path)
    parser.add_argument("--offline-layout", type=Path, help="exclusive new regular .img file for offline tests; never flash it")
    parser.add_argument("--export-protected", type=Path, help="save protected slices to a new private local directory, never upload")
    parser.add_argument("--match-reported-profile", type=Path, help="compare raw GPT against an EDL transcript profile")
    parser.add_argument("--expected-sha256", help="trusted SHA-256 of the complete original backup")
    args = parser.parse_args()
    try:
        require(not args.offline_layout or (args.expected_sha256 and args.offline_layout.suffix == ".img"),
                "offline layout requires expected backup SHA-256 and a new .img output")
        require(not args.export_protected or (args.expected_sha256 and not args.offline_layout),
                "protected export requires expected backup hash and is a separate operation from offline layout")
        # Reject paths such as /dev/mmcblk0 before opening them.
        require(stat.S_ISREG(args.backup.lstat().st_mode), "backup must be a regular file, not a device or symlink")
        fd = os.open(args.backup, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
        with os.fdopen(fd, "rb") as f:
            before = os.fstat(f.fileno())
            result = report(f)
            after = os.fstat(f.fileno())
            require((before.st_size, before.st_mtime_ns, before.st_ctime_ns) ==
                    (after.st_size, after.st_mtime_ns, after.st_ctime_ns), "backup changed during inspection")
            if args.match_reported_profile:
                with args.match_reported_profile.open(encoding="utf-8") as pf:
                    verify_reported_profile(result, json.load(pf))
                result["matched_reported_profile"] = True
            if args.expected_sha256:
                require(result["backup_sha256"] == args.expected_sha256.lower(), "full backup SHA-256 differs")
            if args.export_protected:
                export_protected(f, args.export_protected, result)
            if args.offline_layout:
                created = False
                try:
                    fd = os.open(args.offline_layout, os.O_RDWR | os.O_CREAT | os.O_EXCL, 0o600)
                    created = True
                    with os.fdopen(fd, "w+b") as out:
                        result["offline_rootfs"] = offline_layout(f, out)
                        check = os.fstat(f.fileno())
                        require((before.st_size, before.st_mtime_ns, before.st_ctime_ns) ==
                                (check.st_size, check.st_mtime_ns, check.st_ctime_ns), "backup changed during layout")
                except (OSError, ValueError):
                    if created:
                        args.offline_layout.unlink()
                    raise
        print(json.dumps(result, indent=2, ensure_ascii=False))
    except (OSError, ValueError) as e:
        parser.exit(1, f"JZ02 GPT: {e}\n")


if __name__ == "__main__":
    main()
