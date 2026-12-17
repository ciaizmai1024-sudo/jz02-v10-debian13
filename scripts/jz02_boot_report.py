#!/usr/bin/env python3
"""Inspect only the factory boot partitions inside a local, regular backup file."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import stat
import struct

from jz02_gpt import SECTOR, inspect, read_at, require, verify_reported_profile

MAGIC = bytes.fromhex("d00dfeed")

def root_fdt(raw, off):
    _, size, structure, strings, _, version, _, _, ssize, stsize = struct.unpack_from(">10I", raw, off)
    if not 17 <= version <= 20 or not 40 <= structure < size <= min(2*1024*1024, len(raw)-off):
        return None
    if not 40 <= strings < size or strings+ssize > size or structure+stsize > size:
        return None
    data = raw[off+structure:off+structure+stsize]
    names = raw[off+strings:off+strings+ssize]
    if len(data) < 8 or data[:5] != b"\0\0\0\1\0":
        return None
    i, properties = 8, {}
    while i+4 <= len(data):
        token, = struct.unpack_from(">I", data, i)
        i += 4
        if token == 4:
            continue
        if token != 3:
            break
        if i+8 > len(data):
            return None
        n, nameoff = struct.unpack_from(">II", data, i)
        i += 8
        end = names.find(b"\0", nameoff)
        if end < 0 or n > len(data)-i:
            return None
        name = names[nameoff:end]
        value = data[i:i+n]
        i += (n+3)&~3
        if name in (b"model", b"compatible") and 0 < n <= 256:
            try:
                decoded = value.rstrip(b"\0").decode("ascii").split("\0")
            except UnicodeError:
                continue
            if all(v.isprintable() for v in decoded):
                properties[name.decode()] = decoded
        elif name in (b"qcom,msm-id", b"qcom,board-id", b"qcom,pmic-id") and 0 < n <= 128 and not n%4:
            properties[name.decode()] = [hex(v[0]) for v in struct.iter_unpack(">I", value)]
    return {"offset_in_partition": off, "dtb_bytes": size, **properties} if "compatible" in properties else None

def report_image(raw, scan=False):
    fmt = "unrecognized"
    if raw.startswith(b"ANDROID!"):
        fmt = "Android boot image"
    elif raw.startswith(b"\x7fELF") and raw[4] in (1,2):
        fmt = "ELF" + ("32" if raw[4] == 1 else "64")
    elif raw.startswith(MAGIC):
        fmt = "FDT"
    result = {"format":fmt, "partition_bytes":len(raw), "sha256":hashlib.sha256(raw).hexdigest()}
    if scan:
        found = []
        at = raw.find(MAGIC)
        while 0 <= at <= len(raw)-40 and len(found) < 100:
            dtb = root_fdt(raw, at)
            if dtb:
                found.append(dtb)
            at = raw.find(MAGIC, at+4)
        result["uncompressed_dtb_matches"] = found
    return result

def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("backup", type=Path)
    p.add_argument("--profile", type=Path, default=Path(__file__).with_name("jz02-v10-reported.json"))
    a = p.parse_args()
    try:
        require(stat.S_ISREG(a.backup.lstat().st_mode), "backup must be a regular file, not a device or symlink")
        fd = os.open(a.backup, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
        with os.fdopen(fd,"rb") as f, a.profile.open(encoding="utf-8") as profile:
            parts = inspect(f)[5]
            from uuid import UUID
            actual = {"disk_bytes": os.fstat(f.fileno()).st_size, "sector_size": SECTOR,
                      "sectors": os.fstat(f.fileno()).st_size//SECTOR,
                      "partitions": {name: {"start_lba": r[2], "end_lba": r[3],
                                            "bytes": (r[3]-r[2]+1)*SECTOR,
                                            "partition_guid": str(UUID(bytes_le=r[1]))}
                                     for name, (_,r) in parts.items()}}
            verify_reported_profile(actual,json.load(profile))
            result = {}
            for name in ("boot","recovery","aboot","abootbak","hyp","tz","rpm","sbl1"):
                entry = actual["partitions"][name]
                require(entry["bytes"] <= 16*1024*1024, f"{name} exceeds diagnostic read limit")
                result[name] = report_image(read_at(f,entry["start_lba"]*SECTOR,entry["bytes"]),
                                            scan=name in ("boot","recovery","aboot"))
        print(json.dumps(result,indent=2))
    except (OSError, ValueError, KeyError) as e:
        p.exit(1,f"boot report: {e}\n")

if __name__=="__main__":
    main()
