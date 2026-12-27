import unittest
from decimal import Decimal
from study import M,m,FIXTURES,expected,modular,classify,ordered,scalar,grouped

class Controls(unittest.TestCase):
    def test_modular_limits(self):
        self.assertEqual(modular(M+1),m);self.assertEqual(modular(m-1),M)
        self.assertEqual(modular(2*M),-2);self.assertEqual(modular(2*m),0)
    def test_cancellation(self):
        self.assertEqual(expected(FIXTURES['cancel_positive']),M)
        self.assertEqual(expected(FIXTURES['cancel_negative']),m)
        self.assertEqual(expected(FIXTURES['cancel_wide']),0)
    def test_null_semantics(self):
        self.assertIsNone(expected([None,None]));self.assertIsNone(expected([]))
        self.assertEqual(classify(None,'integer',0,'ok'),'empty_or_all_null_zero')
        self.assertEqual(classify(None,'null',None,'ok'),'empty_or_all_null_null')
    def test_noninteger_not_exact(self):
        self.assertEqual(classify(5,'other',5,'ok'),'other_discrepancy')
    def test_order(self):
        self.assertEqual(ordered([M,None,-1],'ascending'),[-1,M,None])
        self.assertEqual(ordered([M,None,-1],'descending'),[M,-1,None])
    def test_actual_native_and_explicit_numpy(self):
        self.assertEqual(scalar('numpy',False,[M,1])[2],str(m))
        self.assertEqual(scalar('numpy',True,[M,1])[2],str(M+1))
    def test_actual_duckdb_native_widening(self):
        actual=scalar('duckdb',False,[M,1]);self.assertEqual(actual[2],str(M+1));self.assertIn('HUGEINT',actual[3])
    def test_actual_arrow_decimal_group(self):
        actual=grouped('pyarrow',True,[('a',M),('a',1),('b',None)])
        self.assertEqual(actual['a'][2],str(M+1));self.assertIn('decimal128',actual['a'][3]);self.assertEqual(actual['b'][1],'null')

if __name__=='__main__':unittest.main()
