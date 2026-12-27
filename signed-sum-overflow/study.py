"""Pinned signed integer reduction matrix on small synthetic quantities."""
import argparse
import csv
import json
import os
import platform
from decimal import Decimal
from numbers import Integral
from pathlib import Path

import duckdb
import numpy as np
import pandas as pd
import polars as pl
import pyarrow as pa
import pyarrow.compute as pc

M=2**63-1; m=-2**63
FIXTURES={
 'ordinary':[12,-7,5], 'max_exact':[M], 'min_exact':[m],
 'positive_over':[M,1], 'negative_over':[m,-1], 'double_positive':[M,M], 'double_negative':[m,m],
 'cancel_positive':[M,1,-1], 'cancel_negative':[m,-1,1], 'cancel_wide':[M,M,m,m,2],
 'mixed_null':[M,None,1], 'null_cancel':[m,None,-1,1], 'all_null':[None,None], 'empty':[],
}
ORDERS=('supplied','reverse','ascending','descending')
ENGINES=('numpy','pandas','polars','duckdb','pyarrow')
PATHS=('native','explicit_wide')
VERSIONS={'numpy':np.__version__,'pandas':pd.__version__,'polars':pl.__version__,'duckdb':duckdb.__version__,'pyarrow':pa.__version__}
PINNED={'numpy':'2.2.6','pandas':'2.2.3','polars':'1.31.0','duckdb':'1.3.2','pyarrow':'19.0.1'}

class Unsupported(Exception):pass

def ordered(values,order):
    if order=='supplied':return list(values)
    if order=='reverse':return list(reversed(values))
    if order not in ORDERS:raise ValueError(order)
    return sorted([v for v in values if v is not None],reverse=order=='descending')+[None]*values.count(None)

def expected(values):
    v=[x for x in values if x is not None]
    return sum(v) if v else None

def modular(n):return (n+2**63)%2**64-2**63

def classify(total,kind,value,status):
    if status!='ok':return status
    if total is None:
        if kind=='null':return 'empty_or_all_null_null'
        if kind=='integer' and value==0:return 'empty_or_all_null_zero'
        return 'empty_or_all_null_other'
    if kind!='integer':return 'other_discrepancy'
    if value==total:return 'exact'
    if not m<=total<=M and value==modular(total):return 'wrapped_int64'
    return 'other_discrepancy'

def result(value,typ):
    # Distinguish Python/int-native and integral Decimal from floating results.
    if value is None or value is pd.NA:return ('ok','null','',typ,'')
    if isinstance(value,(Integral,Decimal)) and not isinstance(value,bool):
        if isinstance(value,Decimal) and (not value.is_finite() or value != value.to_integral_value()):return ('ok','other',str(value),typ,'')
        return ('ok','integer',str(int(value)),typ,'')
    return ('ok','other',str(value),typ,'')

def fail(exc):return ('unsupported' if isinstance(exc,Unsupported) else 'rejected','','','','' if isinstance(exc,Unsupported) else type(exc).__name__)

def polars_type(wide):
    if not wide:return pl.Int64
    if not hasattr(pl,'Int128'):raise Unsupported()
    return pl.Int128

def duck_query(values,wide,grouped=False):
    with duckdb.connect(':memory:') as con:
        con.execute('SET threads=1')
        expr='SUM(CAST(v AS HUGEINT))' if wide else 'SUM(v)'
        if grouped:
            con.execute('CREATE TABLE qty(g VARCHAR, v BIGINT)')
            con.executemany('INSERT INTO qty VALUES (?,?)',values)
            cur=con.execute(f'SELECT g,{expr},typeof({expr}) FROM qty GROUP BY g')
            desc=str(cur.description[1][1]);return {g:result(v,f'{typ} (description {desc})') for g,v,typ in cur.fetchall()}
        con.execute('CREATE TABLE qty(v BIGINT)')
        if values:con.executemany('INSERT INTO qty VALUES (?)',[(x,) for x in values])
        cur=con.execute(f'SELECT {expr},typeof({expr}) FROM qty');desc=str(cur.description[0][1]);v,typ=cur.fetchone();return result(v,f'{typ} (description {desc})')

def scalar(engine,wide,values):
    if engine=='numpy':
        if None in values:raise Unsupported()
        a=np.array(values,dtype=np.int64)
        v=np.sum(a,dtype=object) if wide else np.sum(a)
        return result(v,type(v).__name__)
    if engine=='pandas':
        a=pd.Series(values,dtype=object if wide else 'Int64')
        v=a.sum();return result(v,type(v).__name__)
    if engine=='polars':
        a=pl.Series(values,dtype=pl.Int64).cast(polars_type(wide))
        v=a.sum();return result(v,f'{a.dtype} input; {type(v).__name__} scalar')
    if engine=='duckdb':return duck_query(values,wide)
    if engine=='pyarrow':
        a=pa.array(values,type=pa.int64())
        if wide:a=pc.cast(a,pa.decimal128(38,0))
        v=pc.sum(a);return result(v.as_py(),str(v.type))
    raise AssertionError(engine)

def grouped(engine,wide,pairs):
    names=[g for g,v in pairs];vals=[v for g,v in pairs]
    if engine=='pandas':
        df=pd.DataFrame({'g':names,'v':pd.Series(vals,dtype=object if wide else 'Int64')})
        sums=df.groupby('g',sort=True)['v'].sum()
        return {str(k):result(v,str(sums.dtype)) for k,v in sums.items()}
    if engine=='polars':
        df=pl.DataFrame({'g':names,'v':pl.Series(vals,dtype=pl.Int64).cast(polars_type(wide))})
        sums=df.group_by('g').agg(pl.col('v').sum())
        return {g:result(v,str(sums.schema['v'])) for g,v in sums.iter_rows()}
    if engine=='duckdb':return duck_query(pairs,wide,True)
    if engine=='pyarrow':
        a=pa.array(vals,type=pa.int64())
        if wide:a=pc.cast(a,pa.decimal128(38,0))
        sums=pa.table({'g':pa.array(names), 'v':a}).group_by('g',use_threads=False).aggregate([('v','sum')])
        typ=str(sums.schema.field('v_sum').type)
        return {g:result(v,typ) for g,v in zip(sums.column('g').to_pylist(),sums.column('v_sum').to_pylist())}
    raise Unsupported()

def row(operation,engine,path,order,name,values,outcome):
    status,kind,value,typ,error=outcome
    total=expected(values); v=int(value) if kind=='integer' else None
    return [operation,engine,path,order,name,len(values),sum(x is not None for x in values),'' if total is None else str(total),'' if total is None else int(m<=total<=M),status,kind,value,typ,error,classify(total,kind,v,status)]

def build(out):
    if VERSIONS!=PINNED:raise RuntimeError(f'Expected pinned engine versions, found {VERSIONS}')
    out.mkdir(parents=True,exist_ok=True)
    fixtures={order:{name:[None if v is None else str(v) for v in ordered(values,order)] for name,values in FIXTURES.items()} for order in ORDERS}
    (out/'fixtures.json').write_text(json.dumps(fixtures,indent=2)+'\n')
    rows=[]
    for engine in ENGINES:
        for path in PATHS:
            wide=path=='explicit_wide'
            for order in ORDERS:
                cases={k:ordered(v,order) for k,v in FIXTURES.items()}
                for name,values in cases.items():
                    try:actual=scalar(engine,wide,values)
                    except Exception as exc:actual=fail(exc)
                    rows.append(row('scalar',engine,path,order,name,values,actual))
                if engine=='numpy':continue
                pairs=[(name,v) for name,values in cases.items() for v in values]
                try:actual=grouped(engine,wide,pairs)
                except Exception as exc:actual={name:fail(exc) for name,values in cases.items() if values}
                if set(actual)!={name for name,values in cases.items() if values}:raise AssertionError('Unexpected grouped identities')
                for name,values in cases.items():
                    if values:rows.append(row('grouped',engine,path,order,name,values,actual[name]))
    header=['operation','engine','path','order','fixture','rows','nonnull','expected_math_sum','fits_int64','status','actual_kind','actual_value','actual_type','exception','classification']
    with (out/'results.csv').open('w',newline='') as f:
        w=csv.writer(f,lineterminator='\n');w.writerow(header);w.writerows(rows)
    from collections import Counter
    summary=[]
    for engine in ENGINES:
        for operation in ('scalar','grouped'):
            for path in PATHS:
                selection=[r for r in rows if r[:3]==[operation,engine,path]]
                if not selection:continue
                counts=Counter(r[-1] for r in selection)
                summary.append([operation,engine,path,len(selection),*[counts[k] for k in ('exact','wrapped_int64','rejected','unsupported','other_discrepancy','empty_or_all_null_zero','empty_or_all_null_null','empty_or_all_null_other')]])
    with (out/'summary.csv').open('w',newline='') as f:
        w=csv.writer(f,lineterminator='\n');w.writerow(['operation','engine','path','cases','exact','wrapped_int64','rejected','unsupported','other_discrepancy','empty_or_all_null_zero','empty_or_all_null_null','empty_or_all_null_other']);w.writerows(summary)
    (out/'environment.json').write_text(json.dumps({'versions':VERSIONS,'python_version':platform.python_version(),'platform':platform.platform()},indent=2)+'\n')

if __name__=='__main__':
    a=argparse.ArgumentParser(description=__doc__);a.add_argument('--out',type=Path,required=True);build(a.parse_args().out)
