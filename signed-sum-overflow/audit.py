"""Independent decimal and modular oracle, no import of engine-running study code."""
import argparse
import csv
import json
from collections import Counter,defaultdict
from decimal import Decimal,localcontext
from itertools import product
from pathlib import Path

# Independently enumerate protocol in decimal strings (not imported from study).
P='9223372036854775807'; N='-9223372036854775808'
FIXTURES={'ordinary':['12','-7','5'],'max_exact':[P],'min_exact':[N],
 'positive_over':[P,'1'],'negative_over':[N,'-1'],'double_positive':[P,P],'double_negative':[N,N],
 'cancel_positive':[P,'1','-1'],'cancel_negative':[N,'-1','1'],'cancel_wide':[P,P,N,N,'2'],
 'mixed_null':[P,None,'1'],'null_cancel':[N,None,'-1','1'],'all_null':[None,None],'empty':[]}


def audit(out):
    fixtures=json.loads((out/'fixtures.json').read_text())
    assert set(fixtures)=={'supplied','reverse','ascending','descending'}
    for order,cases in fixtures.items():
        assert set(cases)==set(FIXTURES)
        for name,values in FIXTURES.items():
            if order=='supplied':want=values
            elif order=='reverse':want=values[::-1]
            else:
                nonnull=[x for x in values if x is not None]
                # Deliberately use numeric Decimal key, not Python integer order.
                want=sorted(nonnull,key=Decimal,reverse=order=='descending')+[None]*(len(values)-len(nonnull))
            assert cases[name]==want,(name,order)
    with (out/'results.csv').open() as f:rows=list(csv.DictReader(f))
    expected={(method,engine,path,order,name) for engine,path,order,name in product(('numpy','pandas','polars','duckdb','pyarrow'),('native','explicit_wide'),fixtures,FIXTURES) for method in ('scalar','grouped') if method=='scalar' or (engine!='numpy' and name!='empty')}
    seen=set();groups=defaultdict(Counter);permutations=defaultdict(set);total_checks=0
    for r in rows:
        method,engine,path,order,name=(r[k] for k in ('operation','engine','path','order','fixture'))
        k=(method,engine,path,order,name);assert k in expected and k not in seen;seen.add(k)
        v=fixtures[order][name];nonnull=[x for x in v if x is not None]
        assert int(r['rows'])==len(v) and int(r['nonnull'])==len(nonnull)
        with localcontext() as ctx:
            ctx.prec=100
            total=sum(map(Decimal,nonnull),Decimal(0)) if nonnull else None
        assert r['expected_math_sum']==('' if total is None else str(total))
        if total is None:assert r['fits_int64']==''
        else:assert int(r['fits_int64'])==int(Decimal(N)<=total<=Decimal(P))
        status,kind,act=r['status'],r['actual_kind'],r['actual_value']
        if engine=='numpy' and None in v:
            assert status=='unsupported' and not kind and not act
            classification='unsupported'
        elif status=='rejected':
            assert r['exception'] and not kind and not act; classification='rejected'
        elif status=='unsupported':
            classification='unsupported'
        else:
            assert status=='ok' and r['actual_type'] and not r['exception']
            if kind=='null':assert not act
            if total is None:
                if kind=='null':classification='empty_or_all_null_null'
                elif kind=='integer' and Decimal(act)==0:classification='empty_or_all_null_zero'
                else:classification='empty_or_all_null_other'
            elif kind!='integer':classification='other_discrepancy'
            else:
                actual=Decimal(act);assert actual==actual.to_integral_value()
                if actual==total:classification='exact'
                else:
                    _,rem=divmod(int(total),18446744073709551616)
                    signed=rem if rem<9223372036854775808 else rem-18446744073709551616
                    classification='wrapped_int64' if not Decimal(N)<=total<=Decimal(P) and actual==signed else 'other_discrepancy'
        assert r['classification']==classification,(k,r['classification'],classification)
        groups[method,engine,path][classification]+=1
        permutations[method,engine,path,name].add((classification,kind,act))
        total_checks+=1
    assert seen==expected and total_checks==976
    with (out/'summary.csv').open() as f:summaries=list(csv.DictReader(f))
    seen_summary=set()
    for r in summaries:
        k=(r['operation'],r['engine'],r['path']);assert k in groups and k not in seen_summary;seen_summary.add(k)
        c=groups[k];assert int(r['cases'])==sum(c.values())
        for cls in ('exact','wrapped_int64','rejected','unsupported','other_discrepancy','empty_or_all_null_zero','empty_or_all_null_null','empty_or_all_null_other'):
            assert int(r[cls])==c[cls],(k,cls)
    assert seen_summary==set(groups) and len(groups)==18
    varying=sum(len(v)>1 for v in permutations.values())
    totals=sum(groups.values(),Counter())
    print(f'PASS: 56 fixture/order definitions, {total_checks} exact independent Decimal/modular/classification checks, {len(groups)} summary rows, {len(permutations)} quartet controls; {varying} observed output/category changes across orders')
    print(dict(sorted(totals.items())))

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--out',type=Path,required=True);audit(p.parse_args().out)
