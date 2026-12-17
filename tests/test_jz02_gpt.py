import hashlib
import copy
import json
import importlib.util
from pathlib import Path
import struct
import tempfile
import unittest
import uuid

p = Path(__file__).resolve().parents[1] / "scripts/jz02_gpt.py"
spec = importlib.util.spec_from_file_location("jz_gpt", p)
g = importlib.util.module_from_spec(spec)
spec.loader.exec_module(g)


def header(cur, other, table, entries):
    raw = bytearray(g.SECTOR)
    g.HEADER.pack_into(raw, 0, b"EFI PART", 0x10000, 92, 0, 0, cur, other,
                       34, g.SECTORS - 34, uuid.UUID(int=42).bytes_le,
                       table, len(entries)//128, 128, g.crc(entries))
    struct.pack_into("<I", raw, 16, g.crc(raw[:92]))
    return raw


def fixture(f, *, overlap=False, omit=None, mismatch=False, userdata_at_end=True, slots=128, backup_table=None, pmbr_count=g.SECTORS-1):
    # Invented boundaries and GUIDs. Not observations about a JZ02.
    f.truncate(g.DISK_BYTES)
    mbr = bytearray(g.SECTOR)
    mbr[450] = 0xee
    struct.pack_into("<II", mbr, 454, 1, pmbr_count)
    mbr[-2:] = b"\x55\xaa"
    entries = bytearray(slots * 128)
    names = sorted(g.REQUIRED - {omit})
    if not userdata_at_end:
        names[-1], names[-2] = names[-2], names[-1]
    for i, name in enumerate(names):
        start = 100 + 16 * i
        end = start + (16 if overlap and i == 0 else 15)
        g.ENTRY.pack_into(entries, i * 128, uuid.UUID(int=1).bytes_le,
                          uuid.UUID(int=10+i).bytes_le, start, end, 0, name.encode("utf-16-le"))
    alt = bytearray(entries)
    if mismatch:
        alt[48] = ord("Z")
    f.seek(0)
    f.write(mbr + header(1, g.SECTORS - 1, 2, entries) + entries)
    table = g.SECTORS - 33 if backup_table is None else backup_table
    f.seek(table * g.SECTOR)
    f.write(alt)
    f.seek((g.SECTORS - 1) * g.SECTOR)
    f.write(header(g.SECTORS - 1, 1, table, alt))
    f.flush()


class GPT(unittest.TestCase):
    def check(self, match, **kwargs):
        with tempfile.TemporaryFile() as f:
            fixture(f, **kwargs)
            if match:
                with self.assertRaisesRegex(ValueError, match):
                    g.inspect(f)
            else:
                _, first, last, _, _, parts = g.inspect(f)
                self.assertEqual((first, last), (34, 7569374))
                self.assertEqual(set(parts), g.REQUIRED)

    def test_valid(self):
        self.check(None)

    def test_vendor_compact_array_with_gap_is_read_only(self):
        with tempfile.TemporaryFile() as f, tempfile.TemporaryFile() as out:
            fixture(f, slots=28)
            self.assertEqual(set(g.inspect(f)[5]), g.REQUIRED)
            with self.assertRaisesRegex(ValueError, "compact factory GPT"):
                g.offline_layout(f, out)
            self.assertEqual(out.seek(0, 2), 0)

    def test_vendor_compact_backup_overlap_rejected(self):
        with tempfile.TemporaryFile() as f:
            fixture(f, slots=28, backup_table=g.SECTORS-34)
            with self.assertRaisesRegex(ValueError, "backup GPT array outside"):
                g.inspect(f)

    def test_vendor_compact_array_disagreement_rejected(self):
        self.check("disagree", slots=28, mismatch=True)

    def test_stock_saturated_pmbr_accepted_with_compact_gpt(self):
        self.check(None, slots=28, pmbr_count=0xffffffff)

    def test_unrelated_pmbr_count_still_rejected(self):
        self.check("protective MBR does not describe", slots=28, pmbr_count=350241)

    def test_overlap(self):
        self.check("overlapping", overlap=True)

    def test_disagree(self):
        self.check("disagree", mismatch=True)

    def test_missing_sec(self):
        self.check("missing.*sec", omit="sec")

    def test_candidate_preserves_entries_and_extends_userdata_only(self):
        with tempfile.TemporaryFile() as f, tempfile.TemporaryFile() as out:
            fixture(f)
            _, lo, hi, _, _, original = g.inspect(f)
            proposed = g.offline_layout(f, out)
            new_lo, new_hi, _, entries = g.header_at(out, 1, g.SECTORS-1)
            mapped = g.partition_map(entries, new_lo, new_hi)
            self.assertEqual(proposed["end_lba"], 7569374)
            self.assertEqual(mapped["rootfs"][1][1:3], original["userdata"][1][1:3])
            for name in g.PROTECTED:
                self.assertEqual(mapped[name], original[name])
            self.assertEqual(g.inspect(f)[5], original)

    def test_candidate_refuses_non_tail_userdata(self):
        with tempfile.TemporaryFile() as f, tempfile.TemporaryFile() as out:
            fixture(f, userdata_at_end=False)
            with self.assertRaisesRegex(ValueError, "not the physical tail"):
                g.offline_layout(f, out)

    def test_protected_export_check_length_hash_and_no_overwrite(self):
        with tempfile.TemporaryDirectory() as d, tempfile.TemporaryFile() as f:
            fixture(f)
            parts = g.inspect(f)[5]
            metadata = {"partitions": {}}
            for name in g.PROTECTED:
                start, end = parts[name][1][2:4]
                size = (end-start+1)*g.SECTOR
                metadata["partitions"][name] = dict(start_lba=start, bytes=size, sha256=hashlib.sha256(bytes(size)).hexdigest())
            out = Path(d) / "protected"
            g.export_protected(f, out, metadata)
            for name in g.PROTECTED:
                path = out / (name + ".bin")
                self.assertEqual(path.stat().st_size, metadata["partitions"][name]["bytes"])
                self.assertEqual(path.stat().st_mode & 0o777, 0o600)
            with self.assertRaises(FileExistsError):
                g.export_protected(f, out, metadata)

    def test_profile_detects_boot_size_and_guid_mismatch(self):
        with (Path(__file__).resolve().parents[1] / "profiles/jz02-v10-reported.json").open() as f:
            profile = json.load(f)
        profile["partitions"]["userdata"]["partition_guid"] = "00000000-0000-4000-8000-000000000001"
        actual = copy.deepcopy(profile)
        self.assertEqual(actual["partitions"]["boot"]["bytes"], 16*1024*1024)
        self.assertEqual(actual["partitions"]["userdata"]["end_lba"], g.SECTORS-34)
        g.verify_reported_profile(actual, profile)
        actual["partitions"]["boot"]["bytes"] *= 4
        with self.assertRaisesRegex(ValueError, "boot.bytes"):
            g.verify_reported_profile(actual, profile)
        actual = copy.deepcopy(profile)
        actual["partitions"]["userdata"]["partition_guid"] = "unrelated"
        with self.assertRaisesRegex(ValueError, "userdata.partition_guid"):
            g.verify_reported_profile(actual, profile)

    def test_truncated(self):
        with tempfile.TemporaryFile() as f:
            fixture(f)
            f.truncate(300_000_000)
            with self.assertRaisesRegex(ValueError, "regular complete"):
                g.inspect(f)

    def test_bad_primary_crc(self):
        with tempfile.TemporaryFile() as f:
            fixture(f)
            f.seek(512 + 20)
            f.write(b"\0\0\0\0")  # reserved remains zero
            f.seek(512 + 56)
            f.write(b"\xff")
            with self.assertRaisesRegex(ValueError, "header CRC"):
                g.inspect(f)

    def test_bad_backup_entries_crc(self):
        with tempfile.TemporaryFile() as f:
            fixture(f)
            f.seek((g.SECTORS - 33) * 512)
            f.write(b"\xff")
            with self.assertRaisesRegex(ValueError, "entries CRC"):
                g.inspect(f)
