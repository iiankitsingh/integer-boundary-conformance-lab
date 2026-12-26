import csv
from collections import defaultdict
def main():
    a=defaultdict(list);c=defaultdict(dict)
    for r in csv.DictReader(open('results.csv')):
        k=(r['representation'],int(r['offset']),int(r['n']),r['pattern'],r['missing'],int(r['ddof']))
        a[(r['engine'],)+k].append(r['actual_hex'])
        if r['engine'] in ('arrow','arrow_chunked'):c[k+(r['order'],)][r['engine']]=r['actual_hex']
    out=defaultdict(lambda:[0,0])
    for k,v in a.items():
        assert len(v)==3; x=out[k[:3]];x[0]+=1;x[1]+=len(set(v))>1
    for k,d in c.items():
        assert set(d)=={'arrow','arrow_chunked'};x=out[('arrow-vs-chunked',)+k[:2]];x[0]+=1;x[1]+=d['arrow']!=d['arrow_chunked']
    with open('order_chunk_summary.csv','w',newline='') as f:
        w=csv.writer(f);w.writerow(['engine','representation','offset','checks','different'])
        for k,v in sorted(out.items()):w.writerow(list(k)+v)
if __name__=='__main__':main()
