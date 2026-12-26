import unittest,tempfile
from pathlib import Path
from decimal import Decimal
from study import canonical,numeric_equal,mixed,fixtures,write_file,read_file,ENGINES
from audit import raw_equal
class Controls(unittest.TestCase):
    def test_unsigned_bounds(self):
        self.assertEqual(max(v for v in fixtures()["nullable"] if v is not None),2**64-1)
    def test_type_sensitive_canonical(self):
        self.assertNotEqual(canonical(2**53),canonical(float(2**53)))
    def test_binary_rounding(self):
        x=2**64-1;self.assertFalse(numeric_equal(float(x),x));self.assertFalse(raw_equal(canonical(float(x)),str(x)))
    def test_negative_signed_boundary(self):
        x=-2**63;self.assertTrue(numeric_equal(float(x),x))
    def test_null_mask(self):
        self.assertEqual(canonical(None),None);self.assertFalse(numeric_equal(None,0))
    def test_text_ports(self):
        for engine in ENGINES:
            dtype,vals=mixed(engine,True)
            self.assertEqual(vals,list(map(str,[-2**63,-1,0,2**63-1,0,2**53+1,2**63,2**64-1])))
    def test_arrow_round_trip(self):
        with tempfile.TemporaryDirectory() as d:
            f=Path(d)/"x.parquet";v=fixtures()["nullable"];write_file("pyarrow",v,f)
            for eng in ENGINES:
                dt,actual,ids=read_file(eng,f)
                self.assertEqual([canonical(x) for x in actual],[canonical(x) for x in v]);self.assertEqual(ids,list(range(len(v))))
if __name__=="__main__":unittest.main()
