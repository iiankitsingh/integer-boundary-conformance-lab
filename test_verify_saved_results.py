"""Read-only report consistency controls on temporary synthetic archive copies."""
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

import verify_saved_results as verifier


class SavedReportTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        for name in ("results.json", "matrix.csv", "parquet_interoperability.csv"):
            shutil.copyfile(verifier.RESULTS / name, self.root / name)

    def edit(self, change):
        path = self.root / "results.json"
        report = json.loads(path.read_text())
        change(report)
        path.write_text(json.dumps(report))

    def fails(self, message):
        with self.assertRaisesRegex(ValueError, message):
            verifier.verify(self.root)

    def test_original_read_only_no_site_packages(self):
        before = {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in self.root.iterdir()}
        run = subprocess.run([sys.executable, "-S", verifier.__file__, "--results", str(self.root)], capture_output=True, text=True)
        self.assertEqual(run.returncode, 0, run.stderr)
        self.assertIn('"typed_pass": 41', run.stdout)
        self.assertIn('"parquet_pass": 18', run.stdout)
        self.assertEqual(before, {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in self.root.iterdir()})

    def test_duplicate_matrix_covers_missing_operation(self):
        self.edit(lambda r: r["rows"].__setitem__(-1, r["rows"][0]))
        self.fails("Duplicate typed matrix key")

    def test_missing_parquet_pair(self):
        self.edit(lambda r: r["parquet_interoperability"].pop())
        self.fails("Missing/unexpected Parquet matrix keys")

    def test_matching_but_incorrect_actual_and_expected(self):
        def change(report):
            row = report["rows"][0]
            row["actual"][0] = row["expected"][0] = "9007199254740992"
        self.edit(change)
        self.fails("Typed matrix result disagrees")

    def test_decimal_strings_not_numeric_json(self):
        def change(report):
            row = report["rows"][0]
            row["actual"][0] = row["expected"][0] = 9007199254740993
        self.edit(change)
        self.fails("Typed matrix result disagrees")

    def test_wrong_fixture_source(self):
        self.edit(lambda r: r["fixtures"]["signed64"].__setitem__(0, "9007199254740992"))
        self.fails("Fixture mismatch")

    def test_wrong_dtype(self):
        self.edit(lambda r: r["rows"][0].update(dtype="float64"))
        self.fails("Typed matrix result disagrees")

    def test_wrong_na_reason(self):
        self.edit(lambda r: r["rows"][5].update(reason="unspecified"))
        self.fails("Typed matrix result disagrees")

    def test_wrong_parquet_storage_type(self):
        self.edit(lambda r: r["parquet_interoperability"][0].update(storage_type="double"))
        self.fails("Parquet matrix result disagrees")

    def test_csv_summary_mismatch(self):
        path = self.root / "matrix.csv"
        path.write_text(path.read_text().replace("numpy,signed64,construct,int64,PASS,", "numpy,signed64,construct,float64,PASS,"))
        self.fails("CSV summary disagrees with JSON: matrix.csv")

    def test_cross_csv_summary_mismatch(self):
        path = self.root / "parquet_interoperability.csv"
        path.write_text(path.read_text().replace("signed64,pandas,pandas,Int64,int64,PASS", "signed64,pandas,pandas,Int64,double,PASS"))
        self.fails("CSV summary disagrees with JSON: parquet_interoperability.csv")

    def test_control_rounding_and_counts(self):
        b = 2**53
        self.assertEqual([verifier.rounded_binary64(x) for x in (b-1,b,b+1,b+2,b+3,-b-1,-b-3)], [b-1,b,b,b+2,b+4,-b,-b-4])
        self.edit(lambda r: r["float_control"]["explicit_binary64"].update(converted_distinct=8))
        self.fails("Binary64/default-CSV control disagrees")

    def test_fixed_engine_versions(self):
        self.edit(lambda r: r["environment"].update(duckdb="2.0.1"))
        self.fails("Engine-version metadata disagrees")

    def test_cli_nonzero_on_incomplete_summary(self):
        path = self.root / "matrix.csv"
        path.write_text("\n".join(path.read_text().splitlines()[:-1])+"\n")
        run = subprocess.run([sys.executable, "-S", verifier.__file__, "--results", str(self.root)], capture_output=True, text=True)
        self.assertEqual(run.returncode, 1)
        self.assertIn("CSV summary disagrees", run.stderr)


if __name__ == "__main__":
    unittest.main()
