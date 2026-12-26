"""Synthetic cross-engine inner-join identity checks."""
import argparse,csv,json
from pathlib import Path
import pandas as pd
import polars as pl
import duckdb
import pyarrow as pa
import numpy as np
ENGINES=("pandas","polars","duckdb","pyarrow")
FIXTURES={"small":0,"positive_2p53":2**53-4,"negative_2p53":-2**53-4,"int64_upper":2**63-9,"int64_lower":-2**63}
LEFT=(0,1,1,2,3,4,5,5,6,7,None,None)
RIGHT=(0,1,2,2,3,4,6,7,8,8,None,None,None)
def fixture(name):
    start=FIXTURES[name]
    l=[(f"L{i:02d}",None if k is None else start+k) for i,k in enumerate(LEFT)]
    r=[(f"R{i:02d}",None if k is None else start+k) for i,k in enumerate(RIGHT)]
    return l,r
def oracle(l,r,null_safe=False,floating=False):
    def eq(a,b):
        if a is None or b is None:return null_safe and a is None and b is None
        return (float(a)==float(b)) if floating else a==b
    return {(a,b) for a,x in l for b,y in r if eq(x,y)}
def pairs(engine,l,r,mode,kind):
    filter_null=mode=="nonnull"
    if filter_null:l=[(i,k) for i,k in l if k is not None];r=[(i,k) for i,k in r if k is not None]
    if kind=="float64":
        l=[(i,None if k is None else float(k)) for i,k in l];r=[(i,None if k is None else float(k)) for i,k in r]
    if engine=="pandas":
        dt="Int64" if kind=="int64" else "float64"
        a=pd.DataFrame({"lid":[x[0] for x in l],"key":pd.array([x[1] for x in l],dtype=dt)})
        b=pd.DataFrame({"rid":[x[0] for x in r],"key":pd.array([x[1] for x in r],dtype=dt)})
        z=a.merge(b,on="key",how="inner");out=list(zip(z["lid"],z["rid"]));dtype=(str(a.key.dtype),str(b.key.dtype))
    elif engine=="polars":
        dt=pl.Int64 if kind=="int64" else pl.Float64
        a=pl.DataFrame({"lid":[x[0] for x in l],"key":pl.Series([x[1] for x in l],dtype=dt)})
        b=pl.DataFrame({"rid":[x[0] for x in r],"key":pl.Series([x[1] for x in r],dtype=dt)})
        z=a.join(b,on="key",how="inner",nulls_equal=mode=="nullsafe");out=z.select("lid","rid").rows();dtype=(str(a.schema["key"]),str(b.schema["key"]))
    elif engine=="duckdb":
        dt="BIGINT" if kind=="int64" else "DOUBLE"
        with duckdb.connect(":memory:",config={"threads":1}) as con:
            con.execute(f"CREATE TABLE a(lid VARCHAR, key {dt})");con.execute(f"CREATE TABLE b(rid VARCHAR, key {dt})")
            con.executemany("INSERT INTO a VALUES (?, ?)",l);con.executemany("INSERT INTO b VALUES (?, ?)",r)
            op="IS NOT DISTINCT FROM" if mode=="nullsafe" else "="
            out=con.execute(f"SELECT lid,rid FROM a JOIN b ON a.key {op} b.key").fetchall()
            dtype=tuple(con.execute(f"SELECT data_type FROM information_schema.columns WHERE table_name='{name}' AND column_name='key'").fetchone()[0] for name in ("a","b"))
    elif engine=="pyarrow":
        if mode=="nullsafe":raise NotImplementedError("No explicit native null-safe mode tested")
        dt=pa.int64() if kind=="int64" else pa.float64()
        a=pa.table({"lid":pa.array([x[0] for x in l],type=pa.string()),"key":pa.array([x[1] for x in l],type=dt)})
        b=pa.table({"rid":pa.array([x[0] for x in r],type=pa.string()),"key":pa.array([x[1] for x in r],type=dt)})
        z=a.join(b,keys="key",join_type="inner",use_threads=False);out=list(zip(z["lid"].to_pylist(),z["rid"].to_pylist()));dtype=(str(a.schema.field("key").type),str(b.schema.field("key").type))
    else:raise ValueError(engine)
    actual=set(out);assert len(actual)==len(out)
    return actual,dtype
def build(out):
    out.mkdir(parents=True,exist_ok=True);evidence=[];summary=[]
    for name in FIXTURES:
        l,r=fixture(name)
        for engine in ENGINES:
            for mode,kind in (("nonnull","int64"),("nonnull","float64"),("default","int64"),("nullsafe","int64")):
                if engine=="pyarrow" and mode=="nullsafe":continue
                ns=mode=="nullsafe" or (mode=="default" and engine=="pandas")
                exact=oracle(l,r,ns,False);expected=oracle(l,r,ns,kind=="float64")
                try:
                    actual,dtype=pairs(engine,l,r,mode,kind)
                    result={"fixture":name,"engine":engine,"mode":mode,"kind":kind,"input_types":dtype,"status":"pass" if actual==expected else "mismatch","expected_exact":sorted(exact),"expected_declared":sorted(expected),"actual":sorted(actual),"false_pairs":sorted(actual-exact),"missing_pairs":sorted(exact-actual)}
                    summary.append((name,engine,mode,kind,result["status"],len(exact),len(expected),len(actual),len(actual-exact),len(exact-actual),*dtype))
                except Exception as exc:
                    result={"fixture":name,"engine":engine,"mode":mode,"kind":kind,"status":"error","error":type(exc).__name__+": "+str(exc)}
                    summary.append((name,engine,mode,kind,"error",len(exact),len(expected),"","","","",""))
                evidence.append(result)
    payload={"versions":{"numpy":np.__version__,"pandas":pd.__version__,"polars":pl.__version__,"duckdb":duckdb.__version__,"pyarrow":pa.__version__},"fixtures":{n:{side:[[i,None if k is None else str(k)] for i,k in rs] for side,rs in zip(("left","right"),fixture(n))} for n in FIXTURES},"cases":evidence}
    (out/"evidence.json").write_text(json.dumps(payload,indent=2,sort_keys=True)+"\n")
    with (out/"matrix.csv").open("w",newline="") as f:
        w=csv.writer(f,lineterminator="\n");w.writerow(["fixture","engine","mode","key_kind","status","exact_pairs","declared_pairs","actual_pairs","false_vs_exact","missing_vs_exact","left_dtype","right_dtype"]);w.writerows(summary)
    print(f"{len(summary)} cases; {sum(x[4]=='pass' for x in summary)} matched declared representation oracle; {sum(x[4]!='pass' for x in summary)} mismatches/errors")
if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("--out",required=True,type=Path);a=p.parse_args();build(a.out)
