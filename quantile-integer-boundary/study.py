"""Actual public quantile outputs compared with exact rank-specific references."""
import argparse
import csv
from fractions import Fraction as F
import json
import math
import warnings
from pathlib import Path

import duckdb
import numpy as np
import pandas as pd
import polars as pl
import pyarrow as pa
import pyarrow.compute as pc

ROOT = Path(__file__).resolve().parent
BASES = {"small": 10, "above_2p53": 2**53-8, "below_minus_2p53": -2**53-8,
         "int64_max": 2**63-1-31, "int64_min": -2**63}
OFFSETS = {"nine": (0,1,1,2,5,9,11,16,31),
           "twelve": (0,0,1,1,2,4,7,7,12,15,24,31)}
QS = tuple(map(F, ("0","1/8","1/4","1/2","3/4","1")))
ENGINES = ("numpy","pandas","polars","pyarrow","duckdb")
METHODS = ("lower","higher","linear")


def expected(values, q, method):
    vals = sorted(x for x in values if x is not None)
    m = (len(vals)-1)*q
    lo,hi=math.floor(m), math.ceil(m)
    if method=="disc":
        return F(vals[max(0,math.ceil(len(vals)*q)-1)])
    if method in ("lower","direct_lower"):
        return F(vals[lo])
    if method=="higher":
        return F(vals[hi])
    if method in ("linear","cont"):
        return F(vals[lo])+(m-lo)*(vals[hi]-vals[lo])
    raise ValueError(method)


def scalar_fields(v, ref):
    kind=type(v).__module__+"."+type(v).__name__
    if isinstance(v,(int,np.integer)) and not isinstance(v,(bool,np.bool_)):
        value=F(int(v)); representation="integer"; binary_match=None
    elif isinstance(v,(float,np.floating)):
        fv=float(v)
        if not math.isfinite(fv):
            return dict(scalar_type=kind,representation="nonfinite",actual=str(fv),
                        exact_match=False,binary64_match=False,numeric_error=None,status="nonfinite")
        value=F.from_float(fv); representation="float"
        binary_match=value==F.from_float(float(ref))
    else:
        return dict(scalar_type=kind,representation="unsupported",actual=str(v),
                    exact_match=False,binary64_match=None,numeric_error=None,status="unsupported")
    exact=value==ref
    rounded_value_match=value==F.from_float(float(ref))
    return dict(scalar_type=kind,representation=representation,actual=str(value),
                exact_match=exact,binary64_match=binary_match,numeric_error=str(value-ref),
                status="exact" if exact else ("rounded_binary64" if binary_match else ("integer_equal_to_rounded_binary64" if representation=="integer" and rounded_value_match else "different")))


def make_data(engine, values, conn, nullable):
    if engine=="numpy":
        return np.array(values,dtype=np.int64)
    if engine=="pandas":
        return pd.Series(values,dtype="Int64" if nullable else "int64")
    if engine=="polars":
        return pl.Series("x",values,dtype=pl.Int64)
    if engine=="pyarrow":
        return pa.array(values,type=pa.int64())
    if engine=="duckdb":
        conn.execute("CREATE OR REPLACE TABLE sample(x BIGINT)")
        conn.executemany("INSERT INTO sample VALUES (?)",[(v,) for v in values])
        return conn
    raise ValueError(engine)


def estimate(engine,data,q,method):
    qf=float(q)
    if engine=="numpy":
        return np.quantile(data,qf,method=method)
    if engine in ("pandas","polars"):
        return data.quantile(qf,interpolation=method)
    if engine=="pyarrow":
        return pc.quantile(data,q=qf,interpolation=method)[0].as_py()
    if engine=="duckdb":
        fn={"disc":"quantile_disc","cont":"quantile_cont"}[method]
        return data.execute(f"SELECT {fn}(x, ?) FROM sample",[qf]).fetchone()[0]
    raise ValueError(engine)


def lower_order(engine,data,rank):
    if engine=="numpy": return np.sort(data)[rank]
    if engine=="pandas": return data.sort_values().iloc[rank]
    if engine=="polars": return data.sort()[rank]
    if engine=="pyarrow": return pc.take(data,pc.sort_indices(data))[rank].as_py()
    if engine=="duckdb":
        return data.execute("SELECT x FROM sample ORDER BY x LIMIT 1 OFFSET ?",[rank]).fetchone()[0]
    raise ValueError(engine)


def run():
    rows=[]
    conn=duckdb.connect(":memory:",config={"threads":1})
    try:
        for name,base in BASES.items():
            for shape,offsets in OFFSETS.items():
                vals=[base+x for x in reversed(offsets)]
                for engine in ENGINES:
                    methods=("disc","cont") if engine=="duckdb" else METHODS
                    for nullable in (False,True) if engine!="numpy" else (False,):
                        values=vals[:2]+[None]+vals[2:]+[None] if nullable else vals
                        orders=("descending","ascending") if name=="small" and shape=="nine" else ("descending",)
                        for order in orders:
                            data=make_data(engine,values if order=="descending" else list(reversed(values)),conn,nullable)
                            for q in QS:
                                ms=(*methods,"direct_lower") if not nullable and order=="descending" else methods
                                for method in ms:
                                    ref=expected(values,q,method)
                                    key=dict(fixture=name,multiset=shape,engine=engine,nullable=nullable,
                                             order=order,q=str(q),method=method,expected=str(ref))
                                    with warnings.catch_warnings(record=True) as caught:
                                        warnings.simplefilter("always")
                                        try:
                                            v=lower_order(engine,data,int((len(vals)-1)*q)) if method=="direct_lower" else estimate(engine,data,q,method)
                                            result=scalar_fields(v,ref)
                                        except Exception as e:
                                            result=dict(scalar_type=None,representation=None,actual=None,
                                                exact_match=False,binary64_match=None,numeric_error=None,status="exception:"+type(e).__name__)
                                    result["warning_categories"]=";".join(w.category.__name__ for w in caught)
                                    rows.append(key|result)
    finally:
        conn.close()
    return rows


def summarize(rows):
    summary=[]
    for e in ENGINES:
        for m in ("disc","cont","direct_lower") if e=="duckdb" else (*METHODS,"direct_lower"):
            ss=[r for r in rows if r["engine"]==e and r["order"]=="descending" and r["method"]==m]
            summary.append(dict(engine=e,method=m,total=len(ss),exact=sum(r["status"]=="exact" for r in ss),
                rounded=sum(r["status"]=="rounded_binary64" for r in ss),integer_equal_to_rounded=sum(r["status"]=="integer_equal_to_rounded_binary64" for r in ss),different=sum(r["status"]=="different" for r in ss),
                other=sum(r["status"] not in ("exact","rounded_binary64","integer_equal_to_rounded_binary64","different") for r in ss),
                integer=sum(r["representation"]=="integer" for r in ss),warning_cases=sum(bool(r["warning_categories"]) for r in ss)))
    return summary


def main():
    p=argparse.ArgumentParser()
    p.add_argument("--out",type=Path,default=ROOT/"results")
    a=p.parse_args(); a.out.mkdir(parents=True,exist_ok=True)
    rows=run()
    evidence=dict(versions={m.__name__:m.__version__ for m in (np,pd,pl,pa,duckdb)},
        fixtures={k:{n:[str(v+x) for x in reversed(o)] for n,o in OFFSETS.items()} for k,v in BASES.items()},rows=rows)
    (a.out/"evidence.json").write_text(json.dumps(evidence,indent=2)+"\n")
    (a.out/"summary.json").write_text(json.dumps(summarize(rows),indent=2)+"\n")
    with (a.out/"matrix.csv").open("w",newline="") as stream:
        writer=csv.DictWriter(stream,fieldnames=list(rows[0]),lineterminator="\n")
        writer.writeheader();writer.writerows(rows)


if __name__=="__main__": main()
