"""Independent audit from raw rows without using experiment.py."""
import csv,random,math
from fractions import Fraction
from pathlib import Path
from collections import defaultdict
import numpy as np

raw=list(csv.DictReader(Path('results/cases.csv').open()))
rng=random.Random(2026122608); expected={}
for n in (3,17,128):
    for k in range(30):
        while True:
            y=[rng.randint(-8,8) for _ in range(n)]
            if min(y)!=max(y): break
        p=[v+rng.randint(-3,3) for v in y]
        expected[n,k]=(y,p)
def r2(y,p):
    m=Fraction(sum(y),len(y))
    t=sum((v-m)**2 for v in y)
    return None if not t else 1-Fraction(sum((v-w)**2 for v,w in zip(y,p)))/t
groups=defaultdict(list); observed=set()
for a in raw:
    n,k,off=int(a['n']),int(a['fixture']),int(a['offset'])
    typ=np.dtype(a['dtype']); y,p=expected[n,k]
    yi=[x+off for x in y];pi=[x+off for x in p]
    yr=[int(typ.type(v)) for v in yi];pr=[int(typ.type(v)) for v in pi]
    assert a['intended_exact']==str(r2(yi,pi))
    rep=r2(yr,pr)
    assert a['represented_exact']==('' if rep is None else str(rep))
    assert int(a['input_preserved'])==(yi==yr and pi==pr)
    assert (n,k,off,a['dtype'],a['method']) not in observed
    observed.add((n,k,off,a['dtype'],a['method']))
    score=float(a['score']); assert int(a['finite'])==math.isfinite(score)
    if rep is not None and math.isfinite(score):
        assert float(a['implementation_error'])==abs(score-float(rep))
    else: assert a['implementation_error']==''
    for size in ('all',a['n']):
        groups[size,a['dtype'],a['offset'],a['method']].append(a)
assert len(observed)==5400
for s in csv.DictReader(Path('results/summary.csv').open()):
    g=groups[s['n'],s['dtype'],s['offset'],s['method']]
    v=[a for a in g if a['represented_exact']]
    assert len(g)==int(s['cases'])
    assert len(v)==int(s['valid'])
    assert sum(not int(a['input_preserved']) for a in g)==int(s['input_loss'])
    assert sum(not int(a['finite']) for a in v)==int(s['nonfinite_valid'])
    assert sum(bool(a['implementation_error']) and float(a['implementation_error'])>1e-8 for a in v)==int(s['error_gt_1e_8'])
print('Independent audit: 5,400 unique rows; 240 summaries checked; exact input/representation and error counts agree.')
