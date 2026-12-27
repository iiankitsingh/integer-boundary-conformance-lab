"""Independent replay verification of fixed row state and transition evidence."""
import argparse
import hashlib
import json
from collections import Counter
from pathlib import Path

SOURCE = {
    'mixed': ['null','nan','-0x0.0p+0','0x0.0p+0','+inf','-inf','0x1.4000000000000p+0','-0x1.c000000000000p+1','null','nan'],
    'all_missing': ['null','nan','null','nan'],
    'finite_control':['-0x0.0p+0','0x0.0p+0','0x1.4000000000000p+0','-0x1.c000000000000p+1','+inf','-inf'],
}
W=('arrow','pandas-arrow','polars','duckdb')
R=('arrow','pandas-arrow','pandas-numpy','polars','duckdb')
STAGES=(('source','first_file','first_transitions','first'),('first_file','reader_memory','read_transitions','memory'),('reader_memory','second_file','rewrite_transitions','rewrite'),('source','second_file','end_to_end_transitions','end_to_end'))


def verify(result):
    records=result['records']; keys=[(r['fixture'],r['writer'],r['reader']) for r in records]
    assert len(keys)==60 and set(keys)=={(f,w,r) for f in SOURCE for w in W for r in R}
    totals={r:Counter() for r in R}
    firsts={}
    for x in records:
        f,w,r=x['fixture'],x['writer'],x['reader']; n=len(SOURCE[f]); totals[r]['cases']+=1; totals[r]['rows']+=n
        assert [q['state'] for q in x['source']]==SOURCE[f]
        for s in ('source','first_file','reader_memory','second_file'):
            assert [q['id'] for q in x[s]]==list(range(n))
            assert all(q['state'] in SOURCE[f] or q['state'] in ('null','nan') for q in x[s])
        assert x['first_arrow_type']=='double' and x['second_arrow_type']=='double'
        a=tuple(q['state'] for q in x['first_file']); old=firsts.setdefault((f,w),a); assert old==a
        for l,h,key,short in STAGES:
            paired=[(a['state'],b['state']) for a,b in zip(x[l],x[h],strict=True)]
            distinct=Counter(a+' -> '+b for a,b in paired)
            assert dict(distinct)==x[key]
            count=sum(a==b for a,b in paired)
            totals[r][short+'_exact_rows']+=count; totals[r][short+'_exact_cases']+=int(count==n)
            # finite nonzero and infinity controls remain invariant throughout.
            assert all(a in ('null','nan','0x0.0p+0','-0x0.0p+0') or a==b for a,b in paired)
    assert {k:dict(v) for k,v in totals.items()}==result['summary']
    assert sum(x['rows'] for x in totals.values())==400
    return {'cases':60,'row_paths':400,'stage_transitions':1600}

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('result',type=Path);a=p.parse_args()
    d=json.loads(a.result.read_text()); assert d['protocol_sha256']==hashlib.sha256(Path(__file__).with_name('PROTOCOL.md').read_bytes()).hexdigest()
    print(verify(d))
