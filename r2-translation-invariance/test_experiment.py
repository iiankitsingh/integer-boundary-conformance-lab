import unittest
import math
import numpy as np
from fractions import Fraction
from experiment import exact, fraction_audit, centered, calculate, fixtures, OFFSETS

class TestR2(unittest.TestCase):
    def test_known(self):
        self.assertEqual(exact([0,1,4],[0,1,2]),Fraction(7,13))
    def test_translation(self):
        for _,_,y,p in fixtures():
            for o in OFFSETS:
                a=[x+o for x in y]; b=[x+o for x in p]
                self.assertEqual(exact(a,b),exact(y,p))
                self.assertEqual(exact(a,b),fraction_audit(a,b))
    def test_large_exact(self):
        x=2**52;y=np.array([x,x+1,x+4],dtype=np.float64);p=np.array([x,x+1,x+2],dtype=np.float64)
        self.assertAlmostEqual(centered(y,p),7/13)
        self.assertGreater(abs(calculate(y,p)['numpy_native']-7/13),.01)
    def test_input_quantization(self):
        y=np.array([2**24,2**24+1,2**24+4],dtype=np.float32)
        self.assertNotEqual(list(map(int,y)),[2**24,2**24+1,2**24+4])
    def test_constant(self):
        y=np.array([7,7,7],dtype=np.float64)
        self.assertIsNone(exact([7,7,7],[7,8,7]))
        self.assertTrue(math.isnan(centered(y,y)))
    def test_centered_represented_oracle(self):
        x=2**53;y=np.array([x,x+1,x+4],dtype=np.float64);p=np.array([x,x+1,x+2],dtype=np.float64)
        self.assertAlmostEqual(centered(y,p),float(exact(list(map(int,y)),list(map(int,p)))))
        self.assertNotAlmostEqual(centered(y,p),7/13)
if __name__=='__main__':unittest.main()
