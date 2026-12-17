import struct
import sys
from pathlib import Path
import unittest
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from jz02_boot_report import MAGIC, report_image

class Report(unittest.TestCase):
    def test_extract_valid_root_compatible_only(self):
        val = b"qcom,msm8916\0"
        structure = bytes.fromhex("000000010000000000000003") + struct.pack(">II",len(val),0)
        structure += val + bytes((-len(val))%4) + struct.pack(">II",2,9)
        strings = b"compatible\0"
        h = struct.pack(">10I",0xd00dfeed,56+len(structure)+len(strings),56,56+len(structure),
                        40,17,16,0,len(strings),len(structure))
        raw = b"ANDROID!" + bytes(32) + h + bytes(16) + structure + strings
        r = report_image(raw,scan=True)
        self.assertEqual(r["format"],"Android boot image")
        self.assertEqual(r["uncompressed_dtb_matches"][0]["compatible"],["qcom,msm8916"])

    def test_bad_magic_lookalike_ignored(self):
        self.assertEqual(report_image(MAGIC+bytes(84),scan=True)["uncompressed_dtb_matches"],[])
