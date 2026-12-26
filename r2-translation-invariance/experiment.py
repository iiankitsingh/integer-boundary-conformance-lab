from fractions import Fraction
from pathlib import Path
import csv, math, random, warnings
from statistics import median
import numpy as np
import sklearn
from sklearn.metrics import r2_score

SEED=2026122608
SIZES=(3,17,128)
OFFSETS=(0,2**20,2**23,2**24,2**25,2**40,2**48,2**51,2**52,2**53)
DTYPES=(np.float32,np.float64)
METHODS=('numpy_native','sklearn_r2','centered_fsum')

def exact(y,p):
    n=len(y)
    den=n*sum(v*v for v in y)-sum(y)**2
    if den==0: return None
    return Fraction(den-n*sum((a-b)**2 for a,b in zip(y,p)),den)

def fraction_audit(y,p):
    n=len(y)
    avg=Fraction(sum(y),n)
    den=sum((Fraction(v)-avg)**2 for v in y)
    if not den: return None
    return 1-Fraction(sum((a-b)**2 for a,b in zip(y,p)),1)/den

def centered(y,p):
    # Cast represented inputs to float64, not the original integers.
    y=list(map(float,y)); p=list(map(float,p))
    delta=[a-y[0] for a in y]
    mean=math.fsum(delta)/len(delta)
    den=math.fsum((a-mean)**2 for a in delta)
    return 1-math.fsum((a-b)**2 for a,b in zip(y,p))/den if den else float('nan')

def calculate(y,p):
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", RuntimeWarning)
        with np.errstate(all='ignore'):
            return {'numpy_native':float(1-np.sum((y-p)**2)/np.sum((y-np.mean(y))**2)),
                    'sklearn_r2':float(r2_score(y,p,force_finite=False)),
                    'centered_fsum':centered(y,p)}

def fixtures():
    rng=random.Random(SEED)
    for n in SIZES:
        for k in range(30):
            while True:
                y=[rng.randint(-8,8) for _ in range(n)]
                if len(set(y))>1: break
            p=[a+rng.randint(-3,3) for a in y]
            yield n,k,y,p

def fmt(x):
    return '' if x is None else format(float(x),'.17g')

def run(out):
    out=Path(out); out.mkdir(parents=True,exist_ok=True)
    rows=[]
    for n,k,y,p in fixtures():
        want=exact(y,p)
        assert want==fraction_audit(y,p)
        for off in OFFSETS:
            target=[off+i for i in y]; pred=[off+i for i in p]
            assert exact(target,pred)==want
            for typ in DTYPES:
                actual_y=np.array(target,dtype=typ); actual_p=np.array(pred,dtype=typ)
                yi=list(map(int,actual_y)); pi=list(map(int,actual_p))
                rep=exact(yi,pi)
                assert rep==fraction_audit(yi,pi)
                preserved=yi==target and pi==pred
                scores=calculate(actual_y,actual_p)
                for method,score in scores.items():
                    err=abs(score-float(rep)) if rep is not None and math.isfinite(score) else None
                    rows.append(dict(n=n,fixture=k,offset=off,dtype=typ.__name__,method=method,
                        input_preserved=int(preserved),intended_r2=fmt(want),represented_r2=fmt(rep),
                        intended_exact=str(want),represented_exact='' if rep is None else str(rep),
                        representation_gap=fmt(abs(rep-want)) if rep is not None else '',
                        score=fmt(score),finite=int(math.isfinite(score)),implementation_error=fmt(err)))
    with (out/'cases.csv').open('w',newline='') as f:
        w=csv.DictWriter(f,fieldnames=list(rows[0])); w.writeheader(); w.writerows(rows)
    def summarize(items, n):
        r=items[0]
        valid=[x for x in items if x['represented_exact']]
        errs=[float(x['implementation_error']) for x in valid if x['implementation_error']!='']
        gaps=[float(x['representation_gap']) for x in valid]
        return dict(n=n,dtype=r['dtype'],offset=r['offset'],method=r['method'],cases=len(items),
                    input_loss=sum(not x['input_preserved'] for x in items),represented_constant=len(items)-len(valid),
                    valid=len(valid),nonfinite_valid=sum(not x['finite'] for x in valid),
                    error_gt_1e_8=sum(e>1e-8 for e in errs),
                    median_error=fmt(median(errs)) if errs else '',max_error=fmt(max(errs)) if errs else '',
                    max_representation_gap=fmt(max(gaps)) if gaps else '')
    summary=[]
    for typ in DTYPES:
        for off in OFFSETS:
            for method in METHODS:
                group=[r for r in rows if r['dtype']==typ.__name__ and r['offset']==off and r['method']==method]
                for n in ('all',*SIZES):
                    summary.append(summarize(group if n=='all' else [r for r in group if r['n']==n],n))
    with (out/'summary.csv').open('w',newline='') as f:
        w=csv.DictWriter(f,fieldnames=list(summary[0]));w.writeheader();w.writerows(summary)
    (out/'versions.txt').write_text(f'Python {__import__("platform").python_version()}\nNumPy {np.__version__}\nscikit-learn {sklearn.__version__}\nseed {SEED}\n')
    return rows,summary

if __name__=='__main__':
    import argparse
    a=argparse.ArgumentParser(); a.add_argument('--out',default='results'); args=a.parse_args()
    run(args.out)
