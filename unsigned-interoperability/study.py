"""Unsigned integer interoperability and mixed-type native promotion study."""
import argparse,csv,json,tempfile,numbers,math
from decimal import Decimal
from fractions import Fraction
from pathlib import Path
import numpy as np,pandas as pd,polars as pl,duckdb,pyarrow as pa,pyarrow.parquet as pq
ENGINES=("pandas","polars","duckdb","pyarrow")
VALUES=[0,1,2**53-1,2**53,2**53+1,2**53+2,2**63-1,2**63,2**63+1,2**64-2,2**64-1,2**63, None,None]
SIGNED=[-2**63,-1,0,2**63-1]
UNSIGNED=[0,2**53+1,2**63,2**64-1]
def fixtures():
    return {"nonnull":[v for v in VALUES if v is not None],"nullable":VALUES}
def canonical(v):
    if v is None or v is pd.NA:return None
    if isinstance(v,(numbers.Integral,np.integer)) and not isinstance(v,(bool,np.bool_)):return {"type":"int","value":str(int(v))}
    if isinstance(v,(numbers.Real,np.floating)):return {"type":"float","value":float(v).hex()}
    if isinstance(v,Decimal):return {"type":"decimal","value":str(v)}
    if isinstance(v,str):return {"type":"text","value":v}
    raise TypeError(type(v))
def numeric_equal(v,expected):
    if v is None or v is pd.NA:return expected is None
    if expected is None:return False
    if isinstance(v,(float,np.floating)):return math.isfinite(float(v)) and Fraction(float(v))==expected
    if isinstance(v,Decimal):return v==Decimal(expected)
    if isinstance(v,str):return v==str(expected)
    if isinstance(v,(numbers.Integral,np.integer)):return int(v)==expected
    return False
def write_file(engine,vals,file):
    ids=list(range(len(vals)))
    if engine=="pandas":pd.DataFrame({"row":ids,"key":pd.array(vals,dtype="UInt64")}).to_parquet(file,index=False)
    elif engine=="polars":pl.DataFrame({"row":ids,"key":pl.Series(vals,dtype=pl.UInt64)}).write_parquet(file)
    elif engine=="pyarrow":pq.write_table(pa.table({"row":ids,"key":pa.array(vals,type=pa.uint64())}),file)
    elif engine=="duckdb":
        with duckdb.connect(":memory:",config={"threads":1}) as c:
            c.execute("CREATE TABLE x(rowid0 BIGINT,key UBIGINT)")
            c.executemany("INSERT INTO x VALUES (?,?)",list(zip(ids,vals)))
            c.sql('SELECT rowid0 AS "row",key FROM x ORDER BY rowid0').write_parquet(str(file))
def read_file(engine,file):
    if engine=="pandas":
        x=pd.read_parquet(file,dtype_backend="numpy_nullable").sort_values("row");return str(x["key"].dtype),x["key"].tolist(),x["row"].tolist()
    if engine=="polars":
        x=pl.read_parquet(file).sort("row");return str(x.schema["key"]),x["key"].to_list(),x["row"].to_list()
    if engine=="pyarrow":
        x=pq.read_table(file).sort_by("row");return str(x.schema.field("key").type),x["key"].to_pylist(),x["row"].to_pylist()
    if engine=="duckdb":
        with duckdb.connect(":memory:",config={"threads":1}) as c:
            table=c.execute('SELECT "row",key,typeof(key) FROM read_parquet(?) ORDER BY "row"',[str(file)]).fetchall()
        return table[0][2],[r[1] for r in table],[r[0] for r in table]
def mixed(engine,text=False):
    a=[str(x) for x in SIGNED] if text else SIGNED;b=[str(x) for x in UNSIGNED] if text else UNSIGNED
    if engine=="pandas":
        x=pd.concat([pd.Series(a,dtype="string" if text else "Int64"),pd.Series(b,dtype="string" if text else "UInt64")],ignore_index=True);return str(x.dtype),x.tolist()
    if engine=="polars":
        x=pl.concat([pl.DataFrame({"v":pl.Series(a,dtype=pl.String if text else pl.Int64)}),pl.DataFrame({"v":pl.Series(b,dtype=pl.String if text else pl.UInt64)})],how="vertical_relaxed");return str(x.schema["v"]),x["v"].to_list()
    if engine=="pyarrow":
        x=pa.concat_tables([pa.table({"v":pa.array(a,type=pa.string() if text else pa.int64())}),pa.table({"v":pa.array(b,type=pa.string() if text else pa.uint64())})],promote_options="permissive");return str(x.schema.field("v").type),x["v"].to_pylist()
    if engine=="duckdb":
        with duckdb.connect(":memory:",config={"threads":1}) as c:
            dt1,dt2=("VARCHAR","VARCHAR") if text else ("BIGINT","UBIGINT")
            c.execute(f"CREATE TABLE a(i INT,v {dt1})");c.execute(f"CREATE TABLE b(i INT,v {dt2})")
            c.executemany("INSERT INTO a VALUES(?,?)",list(enumerate(a)));c.executemany("INSERT INTO b VALUES(?,?)",[(i+len(a),x) for i,x in enumerate(b)])
            rows=c.execute("SELECT v,typeof(v) FROM (SELECT * FROM a UNION ALL SELECT * FROM b) ORDER BY i").fetchall()
        return rows[0][1],[x[0] for x in rows]
def build(out):
    out.mkdir(parents=True,exist_ok=True);cases=[];matrix=[]
    with tempfile.TemporaryDirectory() as td:
        d=Path(td)
        for name,vals in fixtures().items():
            expected=[canonical(v) for v in vals]
            for writer in ENGINES:
                file=d/f"{name}-{writer}.parquet";write_file(writer,vals,file);schema=pq.read_schema(file);stored=str(schema.field("key").type)
                for reader in ENGINES:
                    dtype,actual,ids=read_file(reader,file);norm=[canonical(v) for v in actual]
                    passed=stored=="uint64" and ids==list(range(len(vals))) and norm==expected and dtype.lower() in ("uint64","ubigint")
                    c=dict(fixture=name,writer=writer,reader=reader,stored_type=stored,read_type=dtype,expected=expected,actual=norm,row_ids=[int(x) for x in ids],status="pass" if passed else "mismatch")
                    cases.append(c);matrix.append((name,writer,reader,stored,dtype,c["status"],len(vals)))
    mixed_cases=[];expected=SIGNED+UNSIGNED
    for engine in ENGINES:
        for text in (False,True):
            try:
                dtype,actual=mixed(engine,text);eq=[numeric_equal(v,e) for v,e in zip(actual,expected)]
                c={"engine":engine,"mode":"text" if text else "native","status":"executed","dtype":dtype,"expected":[str(v) for v in expected],"actual":[canonical(v) for v in actual],"equal":eq,"exact_count":sum(eq),"integer_type_count":sum(canonical(v)["type"]=="int" for v in actual)}
                assert len(actual)==len(expected)
            except Exception as e:c={"engine":engine,"mode":"text" if text else "native","status":"rejected","error_type":type(e).__name__,"message":str(e)}
            mixed_cases.append(c)
    payload={"versions":{k:m.__version__ for k,m in [("numpy",np),("pandas",pd),("polars",pl),("duckdb",duckdb),("pyarrow",pa)]},"parquet_cases":cases,"mixed_cases":mixed_cases}
    (out/"evidence.json").write_text(json.dumps(payload,sort_keys=True,indent=2)+"\n")
    with (out/"parquet_matrix.csv").open("w",newline="") as f:
        w=csv.writer(f,lineterminator="\n");w.writerow(["fixture","writer","reader","stored_type","read_type","status","rows"]);w.writerows(matrix)
    with (out/"mixed_matrix.csv").open("w",newline="") as f:
        w=csv.writer(f,lineterminator="\n");w.writerow(["engine","mode","status","dtype","exact_count","integer_type_count","expected_count"]);w.writerows((c["engine"],c["mode"],c["status"],c.get("dtype",""),c.get("exact_count",""),c.get("integer_type_count",""),len(expected)) for c in mixed_cases)
    print(f"{sum(c['status']=='pass' for c in cases)}/{len(cases)} typed Parquet cases; {len(mixed_cases)} mixed schema cases")
if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("--out",required=True,type=Path);a=p.parse_args();build(a.out)
