from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from jz02_preflight import CHUNK_HEADER, SPARSE_HEADER, sparse_bytes


class Sparse(unittest.TestCase):
    def check(self, match=None, *, blocks=3, tag=0xcac3, payload=b"", extra=b"", size=12):
        with tempfile.TemporaryDirectory() as d:
            img = Path(d) / "sparse.bin"
            img.write_bytes(
                SPARSE_HEADER.pack(0xed26ff3a, 1, 0, 28, 12, 4096, blocks, 1, 0)
                + CHUNK_HEADER.pack(tag, 0, 3, size) + payload + extra)
            if match:
                with self.assertRaisesRegex(ValueError, match):
                    sparse_bytes(img)
            else:
                self.assertEqual(sparse_bytes(img), 12288)

    def test_valid_sparse(self):
        self.check()

    def test_declared_too_small(self):
        self.check("exceed", blocks=2)

    def test_trailing(self):
        self.check("trailing", extra=b"x")

    def test_unknown_chunk(self):
        self.check("invalid sparse chunk", tag=0xffff)

    def test_truncated_raw(self):
        self.check("truncated sparse chunk payload", tag=0xcac1, size=12+12288)
