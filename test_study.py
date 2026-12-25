import collections
import unittest
import study

class StudyTests(unittest.TestCase):
    def test_fixture_definition(self):
        self.assertEqual(len(study.VALUES),20)
        self.assertEqual(len(study.NULLABLE),24)
        self.assertEqual(study.NULLABLE.count(None),2)
        self.assertIn(-(2**63),study.VALUES)
        self.assertIn(2**63-1,study.VALUES)
        self.assertIn(2**53+1,study.VALUES)
        self.assertTrue(all(study.LOW<=x<=study.HIGH for x in study.VALUES))
    def test_independent_oracle(self):
        values=[2**53 + 1, 2**53, 2**53+1, None, None]
        self.assertEqual(study.oracle(values,"sort"),[2**53,2**53+1,2**53+1,None,None])
        self.assertEqual(study.oracle(values,"dedup"),[2**53,2**53+1,None])
        self.assertEqual(study.oracle(values,"group_count"),[[2**53,1],[2**53+1,2],[None,2]])
    def test_canonical_representation_preserves_integer_type(self):
        self.assertNotEqual(study.canonical(2**53),study.canonical(float(2**53)))
        self.assertEqual(study.canonical([2**63-1,None]),["9223372036854775807",None])
    def test_typed_matrix(self):
        rows=study.run_matrix()
        self.assertEqual(len(rows),48)
        self.assertEqual(len({(r["engine"],r["fixture"],r["operation"]) for r in rows}),48)
        self.assertEqual(collections.Counter(r["status"] for r in rows),{"PASS":41,"NOT_APPLICABLE":7})
        for r in rows:
            if r["status"]=="PASS":
                self.assertEqual(r["expected"],r["actual"],r)
    def test_parquet_cross(self):
        rows=study.interoperability()
        self.assertEqual(len(rows),18)
        self.assertEqual(collections.Counter(r["status"] for r in rows),{"PASS":18})
        for r in rows:
            self.assertEqual(r["actual"],r["expected"],r)
            self.assertEqual(r["storage_type"],"int64")
    def test_float_negative_control(self):
        result=study.float_control()
        explicit=result["explicit_binary64"]
        self.assertEqual(explicit["source_distinct"],8)
        self.assertEqual(explicit["converted_distinct"],6)
        self.assertEqual(result["pandas_default_csv"]["non_null_distinct"],6)
        self.assertEqual(result["pandas_default_csv"]["dtype"],"float64")
if __name__=="__main__":
    unittest.main()
