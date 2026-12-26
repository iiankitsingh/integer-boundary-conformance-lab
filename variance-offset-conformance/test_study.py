from fractions import Fraction as F
import unittest
from study import fixture,oracle,computed,OFFSETS
import duckdb
class Tests(unittest.TestCase):
    def test_exact_fraction(self):
        self.assertEqual(oracle([1,2,3],0),F(2,3));self.assertEqual(oracle([1,2,3],1),1)
    def test_null_and_undefined(self):
        self.assertEqual(oracle([None,1,2],0),F(1,4));self.assertIsNone(oracle([1,None],1))
    def test_constant(self):self.assertEqual(oracle([4,4,4,None],1),0)
    def test_translation(self):
        for B in OFFSETS:
            v=[B+x for x in (-3,0,1,7)]
            self.assertTrue(all(int(float(x))==x for x in v))
            self.assertEqual(oracle(v,1),oracle([-3,0,1,7],1))
    def test_order_group(self):
        orders=[fixture(31,'sparse',True,x) for x in ('asc','desc','shuffle')]
        self.assertEqual(len(set(oracle(x,1) for x in orders)),1)
        self.assertTrue(all(x.count(None)==4 for x in orders))
    def test_exact_control_all_engines(self):
        c=duckdb.connect(':memory:');c.execute('SET threads=1')
        for ddof,values in computed([1,2,3,None],c):
            for v in values.values():self.assertAlmostEqual(v,float(oracle([1,2,3,None],ddof)))
        c.close()
if __name__=='__main__':unittest.main()
