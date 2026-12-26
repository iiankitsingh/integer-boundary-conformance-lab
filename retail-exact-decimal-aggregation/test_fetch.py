"""Test the actual fetcher's hash and extraction path without a network download."""
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
import fetch
class TestFetch(unittest.TestCase):
    def test_pinned_archive(self):
        if not Path("data/retail.zip").exists():self.skipTest("original pinned source archive not present")
        with tempfile.TemporaryDirectory() as temp:
            with patch.object(fetch,"urlopen",side_effect=lambda *a,**kw:Path("data/retail.zip").open("rb")):
                fetch.main(Path(temp))
            self.assertEqual((Path(temp)/"Online Retail.xlsx").read_bytes(),Path("data/Online Retail.xlsx").read_bytes())
