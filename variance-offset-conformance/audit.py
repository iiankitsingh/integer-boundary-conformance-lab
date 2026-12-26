"""Independent rational central-deviation oracle and aggregate audit."""
import csv,math,statistics
from fractions import Fraction as F
from collections import defaultdict
from functools import lru_cache
@lru_cache(None)
def ref(n,pat,missing,dof):
    v=[]
    for i in range(n):
        if missing and ((i and i%7==0) or (n==5 and i==1)):continue
        if pat=='periodic': tmp=(i*7)%11-4
        elif pat=='sparse':tmp=19 if i%13==0 else -3 if i%7==0 else 0
        else:tmp=0 if n-1==i else 2 if i%2 else -2
        v.append(F(tmp))
    mean=sum(v)/len(v);return sum((x-mean)**2 for x in v)/(len(v)-dof),len(v)
def close(a,b):assert math.isclose(float(a),float(b),rel_tol=1e-12,abs_tol=1e-24),(a,b)
def main():
    rows=list(csv.DictReader(open('results.csv'))); assert len(rows)==8640
    seen=set(); grouped=defaultdict(list); order=defaultdict(list); chunk=defaultdict(dict)
    for r in rows:
        B,n,dof=int(r['offset']),int(r['n']),int(r['ddof']); missing=r['missing']=='True';pat=r['pattern']
        key=(B,n,pat,missing,r['order'],r['representation'],dof,r['engine'])
        assert key not in seen;seen.add(key)
        oracle,count=ref(n,pat,missing,dof)
        assert F(r['exact'])==oracle and count==int(r['nonnull'])
        if r['status']=='finite':
            actual=float.fromhex(r['actual_hex']);close(actual,r['actual'])
            assert math.isfinite(actual)
            delta=abs(F(actual)-oracle); rel=delta/abs(oracle)
            close(delta,r['abs_error']);close(rel,r['rel_error'])
            assert (actual==float(oracle))==(r['correct_round']=='True')
            assert (rel>F(1,100_000_000))==(r['large_error']=='True')
        grouped[r['engine'],r['representation'],B].append(r)
        order[r['engine'],r['representation'],B,n,pat,missing,dof].append(r['actual_hex'])
        if r['engine'] in ('arrow','arrow_chunked'):chunk[r['representation'],B,n,pat,missing,dof,r['order']][r['engine']]=r['actual_hex']
    for r in csv.DictReader(open('summary.csv')):
        z=grouped[r['engine'],r['representation'],int(r['offset'])]
        fin=[x for x in z if x['status']=='finite']
        assert (len(z),len(fin),sum(x['correct_round']=='True' for x in z),sum(x['large_error']=='True' for x in z))==(int(r['checks']),int(r['finite']),int(r['correct_round']),int(r['large_error']))
        rel=[float(x['rel_error']) for x in fin];close(max(rel),r['max_relative_error']);close(statistics.median(rel),r['median_relative_error'])
    order_stats=defaultdict(lambda:[0,0]); chunk_stats=defaultdict(lambda:[0,0])
    for k,values in order.items():
        assert len(values)==3; a=order_stats[k[:3]];a[0]+=1;a[1]+=len(set(values))>1
    for k,d in chunk.items():
        assert set(d)=={'arrow','arrow_chunked'}
        a=chunk_stats[k[:2]];a[0]+=1;a[1]+=d['arrow']!=d['arrow_chunked']
    for r in csv.DictReader(open('order_chunk_summary.csv')):
        k=(r['engine'],r['representation'],int(r['offset']))
        if r['engine']=='arrow-vs-chunked': val=chunk_stats[k[1:]]
        else:val=order_stats[k]
        assert val==[int(r['checks']),int(r['different'])]
    print('Audit PASS: 8,640 exact represented-input variance rows; 60 aggregate summaries; '+str(len(order))+' order groups and '+str(len(chunk))+' Arrow chunk comparisons.')
if __name__=='__main__':main()
