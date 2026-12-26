import unittest
from decimal import Decimal as D,ROUND_HALF_EVEN,ROUND_HALF_UP
from study import scaled_integer,cents,within_half_cent,float_cents,width_ok,arrow_sum,policy_summary
class Test(unittest.TestCase):
    def test_exact_token(self):
        self.assertEqual(scaled_integer(D("0.00500000000000001"),10**17),500000000000001)
        self.assertEqual(scaled_integer(D("-1.230"),1000),-1230)
    def test_signed_rounding(self):
        for x in range(-500,501):
            v=D(x)/1000
            self.assertEqual(cents(x,1000),int(v.quantize(D(".01"),rounding=ROUND_HALF_EVEN)*100))
            self.assertEqual(cents(x,1000,True),int(v.quantize(D(".01"),rounding=ROUND_HALF_UP)*100))
    def test_width_guard(self):
        self.assertTrue(width_ok([1,-2,3],6))
        self.assertFalse(width_ok([2**63-1,-1],2**63-1))
    def test_half_cent(self):
        self.assertTrue(within_half_cent(5,1000))
        self.assertTrue(within_half_cent(-5,1000))
        self.assertFalse(within_half_cent(4,1000))
    def test_float_diagnostic(self):
        self.assertEqual(float_cents(0.005),1)
        self.assertEqual(cents(5,1000),0)
    def test_arrow(self):
        self.assertEqual(arrow_sum([0,1,0,1],[123,-1,-3,10000],3),{0:120,1:9999})
    def test_policy(self):
        self.assertEqual(policy_summary({1:1,2:-2},{1:2,2:-3}),dict(groups=2,changed=2,signed_delta_pence=0,total_absolute_delta_pence=2,max_abs_delta_pence=1))
