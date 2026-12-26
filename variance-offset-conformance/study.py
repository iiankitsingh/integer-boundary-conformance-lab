import csv,math,random,statistics
from fractions import Fraction as F
from collections import defaultdict
from importlib.metadata import version
import numpy as np,pandas as pd,pyarrow as pa,pyarrow.compute as pc,polars as pl,duckdb
OFFSETS=(0,2**30,2**45,2**50,2**52)
SIZES=(5,31,257,4097); PATTERNS=('periodic','sparse','alternating'); ORDERS=('asc','desc','shuffle')
ENGINES=('numpy','pandas','arrow','arrow_chunked','polars','duckdb')
VERSIONS={'numpy':'2.2.6','pandas':'2.2.3','pyarrow':'19.0.1','polars':'1.31.0','duckdb':'2.0.1'}
def deltas(n,pattern):
    if pattern=='periodic':return [(7*i%11)-4 for i in range(n)]
    if pattern=='sparse':return [19 if i%13==0 else -3 if i%7==0 else 0 for i in range(n)]
    if pattern=='alternating':return [0 if i==n-1 else -2 if i%2==0 else 2 for i in range(n)]
    raise ValueError(pattern)
def fixture(n,pattern,missing,order):
    d=deltas(n,pattern)
    if missing: d=[None if (i>0 and i%7==0) or (n==5 and i==1) else v for i,v in enumerate(d)]
    if order=='asc': return sorted(d,key=lambda x:(x is None,0 if x is None else x))
    if order=='desc':return sorted(d,key=lambda x:(x is None,0 if x is None else -x))
    if order=='shuffle':
        random.Random(821+17*n+PATTERNS.index(pattern)+100*int(missing)).shuffle(d);return d
    raise ValueError(order)
def oracle(values,ddof):
    a=[v for v in values if v is not None]; n=len(a)
    return None if n<=ddof else F(n*sum(x*x for x in a)-sum(a)**2,n*(n-ddof))
def computed(values,con):
    floats=[None if x is None else float(x) for x in values]
    assert all(a is None or int(b)==a for a,b in zip(values,floats))
    a=np.array(floats,dtype=np.float64); assert a.dtype==np.float64
    ar=pa.array(floats,type=pa.float64())
    n=len(values); p1=n//3;p2=2*n//3
    chunks=pa.chunked_array([ar.slice(0,p1),ar.slice(p1,p2-p1),ar.slice(p2)])
    s=pd.Series(a,dtype='float64'); ps=pl.Series('v',floats,dtype=pl.Float64)
    con.register('fixture',pa.table({'v':ar}))
    sql=con.execute('SELECT var_pop(v), var_samp(v) FROM fixture').fetchall()[0]
    con.unregister('fixture')
    try:
        for ddof in (0,1):
            yield ddof,dict(numpy=float(np.nanvar(a,ddof=ddof)),pandas=float(s.var(ddof=ddof,skipna=True)),arrow=pc.variance(ar,ddof=ddof).as_py(),arrow_chunked=pc.variance(chunks,ddof=ddof).as_py(),polars=ps.var(ddof=ddof),duckdb=sql[ddof])
    finally: pass
def error(actual,reference):
    if actual is None:return dict(status='null',actual_hex='',actual='',abs_error='',rel_error='',correct_round=False,large_error=False)
    actual=float(actual)
    if not math.isfinite(actual):return dict(status='nonfinite',actual_hex=actual.hex(),actual=actual,abs_error='',rel_error='',correct_round=False,large_error=False)
    d=abs(F.from_float(actual)-reference); rel=d/abs(reference) if reference else (F(0) if d==0 else None)
    return dict(status='finite',actual_hex=actual.hex(),actual=actual,abs_error=float(d),rel_error='' if rel is None else float(rel),correct_round=actual==float(reference),large_error=(d>0 if rel is None else rel>F(1,100_000_000)))
def save(name,rows):
    with open(name,'w',newline='') as f:
        w=csv.DictWriter(f,fieldnames=list(rows[0])); w.writeheader(); w.writerows(rows)
def main():
    assert all(version(k)==v for k,v in VERSIONS.items())
    rows=[]; con=duckdb.connect(':memory:'); con.execute('SET threads=1')
    for B in OFFSETS:
        for n in SIZES:
            for pat in PATTERNS:
                for missing in (False,True):
                    for order in ORDERS:
                        d=fixture(n,pat,missing,order)
                        raw=[None if x is None else B+x for x in d]
                        centered=[None if x is None else float(x)-float(B) for x in raw]
                        assert all(x is None or float(x)==v for x,v in zip(d,centered))
                        for rep,v in [('raw',raw),('centered',d)]:
                            for ddof,actuals in computed(v,con):
                                ref=oracle(v,ddof);assert ref is not None and ref==oracle(d,ddof)
                                for engine,res in actuals.items():
                                    rows.append(dict(offset=B,n=n,pattern=pat,missing=missing,order=order,representation=rep,ddof=ddof,engine=engine,nonnull=sum(x is not None for x in d),exact=str(ref),**error(res,ref)))
    con.close()
    save('results.csv',rows)
    groups=defaultdict(list)
    for r in rows: groups[r['engine'],r['representation'],r['offset']].append(r)
    summary=[]
    for (engine,rep,B),rr in sorted(groups.items()):
        finite=[r for r in rr if r['status']=='finite']; rel=[r['rel_error'] for r in finite if r['rel_error']!='']
        summary.append(dict(engine=engine,representation=rep,offset=B,checks=len(rr),finite=len(finite),correct_round=sum(r['correct_round'] for r in rr),large_error=sum(r['large_error'] for r in rr),max_relative_error=max(rel) if rel else None,median_relative_error=statistics.median(rel) if rel else None))
    save('summary.csv',summary)
if __name__=='__main__': main()
