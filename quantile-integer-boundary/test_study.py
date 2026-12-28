from fractions import Fraction as F
from pathlib import Path
import json
import shutil
import tempfile
import unittest

from audit import audit, reference, rounded_binary64
from study import ROOT, expected, scalar_fields


class QuantileChecks(unittest.TestCase):
    def test_discrete_conventions(self):
        vals=[10,20,30,40,None]
        self.assertEqual(expected(vals,F(1,2),"disc"),20)
        self.assertEqual(expected(vals,F(1,2),"higher"),30)
        self.assertEqual(expected(vals,F(1,2),"lower"),20)
        self.assertEqual(expected(vals,F(1,2),"linear"),25)

    def test_fractional_oracle(self):
        vals=[1,1,10,100,None]
        counts={1:2,10:1,100:1}
        for q in [F(0),F(1,8),F(1,4),F(1,2),F(3,4),F(1)]:
            for mode in ("disc","lower","higher","linear","cont"):
                self.assertEqual(expected(vals,q,mode), reference(counts,q,mode))

    def test_binary64_ties(self):
        self.assertEqual(rounded_binary64(F(2**53+1)),2**53)
        self.assertEqual(rounded_binary64(F(2**53+3)),2**53+4)
        self.assertEqual(rounded_binary64(F(2**63-1)),2**63)
        self.assertEqual(rounded_binary64(F(-2**63+31)),-2**63)

    def test_representation_distinct(self):
        ref=F(2**53+1)
        self.assertEqual(scalar_fields(2**53+1,ref)["status"],"exact")
        self.assertEqual(scalar_fields(float(2**53),ref)["status"],"rounded_binary64")
        self.assertEqual(scalar_fields(2**53,ref)["status"],"integer_equal_to_rounded_binary64")

    def test_full_archived_report(self):
        self.assertEqual(audit(ROOT/"results"),dict(cases=1950,order_controls=150,summary_groups=19,direct_controls=300,warnings=12))

    def test_macos_archive(self):
        self.assertEqual(audit(ROOT/"results-macos-arm64","macos-arm64"),
                         dict(cases=1950,order_controls=150,summary_groups=19,direct_controls=300,warnings=12))

    def test_platform_difference_scope(self):
        linux=json.loads((ROOT/"results"/"evidence.json").read_text())["rows"]
        mac=json.loads((ROOT/"results-macos-arm64"/"evidence.json").read_text())["rows"]
        changes=[(a,b) for a,b in zip(linux,mac) if a!=b]
        self.assertEqual(len(changes),12)
        for a,b in changes:
            self.assertEqual((a["fixture"],a["engine"],a["nullable"],a["method"]),
                             ("int64_max","pandas",True,"linear"))
            self.assertEqual(a["actual"],str(2**63))
            self.assertEqual(b["actual"],str(2**63-1))

    def test_corrupt_observation_detected(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)
            for f in (ROOT/"results").iterdir(): shutil.copy(f,p/f.name)
            f=p/"evidence.json"
            data=json.loads(f.read_text()); data["rows"][0]["actual"]="0"; f.write_text(json.dumps(data))
            with self.assertRaises(AssertionError):audit(p)


if __name__=="__main__":unittest.main()
