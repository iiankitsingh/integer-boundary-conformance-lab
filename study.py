"""Small, offline exact-integer conformance study; no timing claims."""
from __future__ import annotations
import collections
import csv
import io
import json
import numbers
import pathlib
import platform
import tempfile

import numpy as np
import pandas as pd
import polars as pl
import duckdb
import pyarrow as pa
import pyarrow.parquet as pq

LOW, HIGH, B = -(2**63), 2**63 - 1, 2**53
VALUES = [B+1, LOW, B, HIGH, -B-1, -B, 0, 1, -1, B+2, LOW+1, HIGH-1,
          B-1, -B+1, -B-2, B+1, B, HIGH, LOW, 0]
NULLABLE = [*VALUES, None, B+1, None, HIGH]
# Explicit schema and same fixture/order for every engine. Null last, one null group.
def oracle(values, operation):
    if operation == "sort":
        return sorted(values, key=lambda v: (v is None, 0 if v is None else v))
    if operation == "dedup":
        return sorted(set(values), key=lambda v: (v is None, 0 if v is None else v))
    if operation == "group_count":
        c = collections.Counter(values)
        return [[v, c[v]] for v in oracle(values, "dedup")]
    if operation in ("construct", "csv", "parquet"):
        return list(values)
    raise ValueError(operation)

def canonical(value):
    # Decimal strings keep payloads exact even in JS-based JSON viewers.
    if isinstance(value, (tuple, list)):
        return [canonical(v) for v in value]
    if value is None or value is pd.NA:
        return None
    if isinstance(value, numbers.Integral):
        return str(int(value))
    if isinstance(value, numbers.Real):
        return {"float": repr(float(value))}
    raise TypeError(f"Unexpected scalar {type(value)}")

def normal(values):
    return [None if v is pd.NA else v for v in values]

def pandas_ops(values, directory):
    s = pd.Series(pd.array(values, dtype="Int64"), name="value")
    df = s.to_frame()
    yield "construct", normal(s.tolist()), str(s.dtype)
    yield "sort", normal(s.sort_values(na_position="last").tolist()), str(s.dtype)
    yield "dedup", normal(s.drop_duplicates().sort_values(na_position="last").tolist()), str(s.dtype)
    counts = s.value_counts(dropna=False)
    groups = sorted(zip(normal(counts.index.tolist()),counts.tolist()),key=lambda r:(r[0] is None,0 if r[0] is None else r[0]))
    yield "group_count", groups, str(counts.index.dtype)
    df.to_csv(directory/"pd.csv",index=False,na_rep="NULL")
    loaded = pd.read_csv(directory/"pd.csv", dtype={"value":"Int64"}, na_values=["NULL"],keep_default_na=False)
    yield "csv", normal(loaded.value.tolist()), str(loaded.value.dtype)
    df.to_parquet(directory/"pd.parquet",engine="pyarrow",index=False)
    loaded = pd.read_parquet(directory/"pd.parquet",engine="pyarrow")
    yield "parquet", normal(loaded.value.tolist()), str(loaded.value.dtype)

def polars_ops(values,directory):
    df=pl.DataFrame({"value":values},schema={"value":pl.Int64})
    yield "construct",df["value"].to_list(),str(df.schema["value"])
    yield "sort",df.sort("value",nulls_last=True)["value"].to_list(),str(df.schema["value"])
    yield "dedup",df.unique("value").sort("value",nulls_last=True)["value"].to_list(),str(df.schema["value"])
    yield "group_count",df.group_by("value").len().sort("value",nulls_last=True).rows(),str(df.schema["value"])
    csv_path=directory/"pl.csv";df.write_csv(csv_path,null_value="NULL")
    # Each writer produced one known file; do not interpret directory names as globs.
    out=pl.read_csv(csv_path,schema_overrides={"value":pl.Int64},null_values="NULL",glob=False)
    yield "csv",out["value"].to_list(),str(out.schema["value"])
    df.write_parquet(directory/"pl.parquet")
    out=pl.read_parquet(directory/"pl.parquet",glob=False)
    yield "parquet",out["value"].to_list(),str(out.schema["value"])

def duckdb_ops(values,directory):
    conn=duckdb.connect(config={"threads":"1"})
    try:
        conn.execute("create table t (row_id integer, value BIGINT)")
        conn.executemany("insert into t values (?,?)", list(enumerate(values)))
        dtype="BIGINT"
        def col(sql,params=None):
            return [r[0] for r in conn.execute(sql,params or []).fetchall()]
        yield "construct",col("select value from t order by row_id"),dtype
        yield "sort",col("select value from t order by value nulls last"),dtype
        yield "dedup",col("select distinct value from t order by value nulls last"),dtype
        yield "group_count",conn.execute("select value,count(*) from t group by value order by value nulls last").fetchall(),dtype
        # Export a row id as well, use it on reimport, never assume SQL storage ordering.
        path_csv = str(directory/"duck.csv").replace("'","''")
        path_pq = str(directory/"duck.parquet").replace("'","''")
        conn.execute(f"COPY (select row_id,value from t order by row_id) TO '{path_csv}' (FORMAT CSV, HEADER, NULL 'NULL')")
        yield "csv",col("select value from read_csv(?, header=true, columns={'row_id':'INTEGER','value':'BIGINT'}, nullstr='NULL') order by row_id",[str(directory/"duck.csv")]),dtype
        conn.execute(f"COPY (select row_id,value from t order by row_id) TO '{path_pq}' (FORMAT PARQUET)")
        yield "parquet",col("select value from read_parquet(?) order by row_id",[str(directory/"duck.parquet")]),dtype
    finally:
        conn.close()

def numpy_ops(values,directory):
    if None in values:
        return
    a=np.array(values,dtype=np.int64)
    yield "construct",a.tolist(),str(a.dtype)
    yield "sort",np.sort(a).tolist(),str(a.dtype)
    yield "dedup",np.unique(a).tolist(),str(a.dtype)
    unique,counts=np.unique(a,return_counts=True)
    yield "group_count",list(zip(unique.tolist(),counts.tolist())),str(unique.dtype)
    np.savetxt(directory/"np.csv",a,fmt="%d")
    b=np.loadtxt(directory/"np.csv",dtype=np.int64)
    yield "csv",b.tolist(),str(b.dtype)

def run_matrix():
    rows=[]
    with tempfile.TemporaryDirectory(prefix="integer-study-") as tmp:
        directory=pathlib.Path(tmp)
        for label, values in [("signed64", VALUES), ("nullable_signed64", NULLABLE)]:
            for name, impl in [("numpy",numpy_ops),("pandas",pandas_ops),("polars",polars_ops),("duckdb",duckdb_ops)]:
                observed=set()
                generator=impl(values,directory)
                try:
                    for op, actual,dtype in generator:
                        observed.add(op)
                        expected=canonical(oracle(values,op))
                        actual=canonical(actual)
                        status="PASS" if actual==expected else "MISMATCH"
                        rows.append(dict(engine=name,fixture=label,operation=op,dtype=dtype,status=status,actual=actual,expected=expected))
                except Exception as e:
                    rows.append(dict(engine=name,fixture=label,operation="execution",dtype=None,status="ERROR",error=type(e).__name__+": "+str(e)))
                for op in ("construct","sort","dedup","group_count","csv","parquet"):
                    if op in observed:continue
                    reason=("NumPy plain int64 has no native null representation" if name=="numpy" and None in values else "NumPy has no native Parquet reader/writer" if name=="numpy" and op=="parquet" else "not completed after execution error")
                    rows.append(dict(engine=name,fixture=label,operation=op,dtype=None,status="NOT_APPLICABLE" if name=="numpy" else "NOT_RUN",reason=reason))
    return rows

def float_control():
    # Binary64 spacing at 2**53 is 2; use safe range so int(float(v)) is defined.
    vals=[B-1,B,B+1,B+2,B+3,-B,-B-1,-B-2,None]
    numeric=[v for v in vals if v is not None]
    converted=np.array(numeric,dtype=np.float64)
    f=io.StringIO("value\n"+"\n".join("NULL" if v is None else str(v) for v in vals)+"\n")
    inferred=pd.read_csv(f,na_values=["NULL"],keep_default_na=False)
    return {
        "fixture":canonical(vals),
        "explicit_binary64": {"source_distinct":len(set(numeric)), "converted_distinct":len(set(converted.tolist())), "pairs":[[str(x),repr(float(y)),str(int(y))] for x,y in zip(numeric,converted)],"classification":"documented float conversion; not an integer-kernel defect"},
        "pandas_default_csv": {"dtype":str(inferred.value.dtype),"values":[None if pd.isna(x) else repr(float(x)) for x in inferred.value],"non_null_distinct":int(inferred.value.nunique()),"classification":"schema inference control; not a claim of integer-kernel defect"}
    }

def interoperability():
    """Preserve a row id across writer and reader libraries, independent of row order."""
    rows=[]
    with tempfile.TemporaryDirectory(prefix="integer-cross-") as tmp:
        directory=pathlib.Path(tmp)
        conn=duckdb.connect(config={"threads":"1"})
        try:
            for fixture,values in [("signed64",VALUES),("nullable_signed64",NULLABLE)]:
                ids=list(range(len(values)))
                for writer in ("pandas","polars","duckdb"):
                    path=directory/f"{writer}.parquet"
                    if writer=="pandas":
                        pd.DataFrame({"row_id":ids,"value":pd.array(values,dtype="Int64")}).to_parquet(path,engine="pyarrow",index=False)
                    elif writer=="polars":
                        pl.DataFrame({"row_id":ids,"value":values},schema={"row_id":pl.Int64,"value":pl.Int64}).write_parquet(path)
                    else:
                        conn.execute("create or replace table cross_t (row_id bigint, value bigint)")
                        conn.executemany("insert into cross_t values (?,?)", list(zip(ids,values)))
                        escaped=str(path).replace("'","''")
                        conn.execute(f"COPY cross_t TO '{escaped}' (FORMAT PARQUET)")
                    storage_type=str(pq.read_schema(path).field("value").type)
                    for reader in ("pandas","polars","duckdb"):
                        if reader=="pandas":
                            loaded=pd.read_parquet(path,engine="pyarrow",dtype_backend="numpy_nullable").sort_values("row_id")
                            actual=normal(loaded.value.tolist()); dtype=str(loaded.value.dtype)
                        elif reader=="polars":
                            loaded=pl.read_parquet(path,glob=False).sort("row_id")
                            actual=loaded["value"].to_list();dtype=str(loaded.schema["value"])
                        else:
                            cur=conn.execute("select value from read_parquet(?) order by row_id",[str(path)])
                            dtype=str(cur.description[0][1]);actual=[r[0] for r in cur.fetchall()]
                        expected=canonical(values);actual=canonical(actual)
                        rows.append(dict(fixture=fixture,writer=writer,reader=reader,dtype=dtype,storage_type=storage_type,
                                         status="PASS" if storage_type=="int64" and expected==actual else "MISMATCH",expected=expected,actual=actual))
        finally:
            conn.close()
    return rows

def main():
    rows=run_matrix()
    cross=interoperability()
    result={
        "environment":{"python":platform.python_version(),"platform":platform.system(),"os_release":platform.release(),"architecture":platform.machine(),
                       "numpy":np.__version__,"pandas":pd.__version__,"polars":pl.__version__,"duckdb":duckdb.__version__,"pyarrow":pa.__version__},
        "fixtures":{"signed64":canonical(VALUES),"nullable_signed64":canonical(NULLABLE)},
        "rows":rows,"parquet_interoperability":cross,"float_control":float_control()
    }
    target=pathlib.Path("results")
    target.mkdir(exist_ok=True)
    (target/"results.json").write_text(json.dumps(result,indent=2)+"\n")
    with (target/"matrix.csv").open("w",newline="") as f:
        fields=["engine","fixture","operation","dtype","status","reason"]
        w=csv.DictWriter(f,fieldnames=fields)
        w.writeheader()
        for r in rows:
            w.writerow({k:r.get(k) for k in fields})
    with (target/"parquet_interoperability.csv").open("w",newline="") as f:
        fields=["fixture","writer","reader","dtype","storage_type","status"]
        w=csv.DictWriter(f,fieldnames=fields);w.writeheader()
        for r in cross:
            w.writerow({k:r[k] for k in fields})
    print(json.dumps({"parquet_cross":collections.Counter(r["status"] for r in cross),"counts":collections.Counter(r["status"] for r in rows),"environment":result["environment"],"float_control":result["float_control"],"nonpass":[{k:r[k] for k in ("engine","fixture","operation","status")} for r in rows if r["status"] not in ("PASS","NOT_APPLICABLE")]},indent=2))
if __name__=="__main__":
    main()
