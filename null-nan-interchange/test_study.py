import copy
import json
import math
import tempfile
import unittest
from pathlib import Path
import numpy as np
import pandas as pd
from audit import verify
from study import arrow_table, arrow_rows, tag, transitions, run

HERE=Path(__file__).resolve().parent

class Tests(unittest.TestCase):
    def test_null_nan_and_signed_zero(self):
        self.assertEqual([tag(v) for v in (None,pd.NA,np.nan,-0.,0.,np.inf,-np.inf)], ['null','null','nan','-0x0.0p+0','0x0.0p+0','+inf','-inf'])
    def test_explicit_arrow_validity(self):
        t=arrow_table([None,float('nan'),-0.,0.]);self.assertEqual(t['measurement'].null_count,1)
        self.assertEqual([r['state'] for r in arrow_rows(t)],['null','nan','-0x0.0p+0','0x0.0p+0'])
    def test_reject_lost_rows(self):
        with self.assertRaises(AssertionError): transitions([{'id':0,'state':'null'}],[])
        with self.assertRaises(AssertionError): transitions([{'id':0,'state':'null'}],[{'id':1,'state':'nan'}])
    def test_saved_evidence_independent(self):
        d=json.loads((HERE/'results.json').read_text()); self.assertEqual(verify(d)['cases'],60)
        invalid=copy.deepcopy(d);invalid['records'][0]['second_file'][0]['state']='nan'
        with self.assertRaises(AssertionError): verify(invalid)
    def test_replay(self):
        saved=json.loads((HERE/'results.json').read_text())['records']
        with tempfile.TemporaryDirectory() as tmp:self.assertEqual(run(Path(tmp)),saved)
    def test_numpy_pandas_missingness_control(self):
        data=json.loads((HERE/'results.json').read_text()); x=next(r for r in data['records'] if (r['fixture'],r['writer'],r['reader'])==('mixed','arrow','pandas-numpy'))
        self.assertEqual(x['read_transitions']['null -> nan'],2)
        self.assertEqual(x['rewrite_transitions']['nan -> null'],4)
        self.assertEqual(x['end_to_end_transitions']['nan -> null'],2)

if __name__=='__main__':unittest.main()
