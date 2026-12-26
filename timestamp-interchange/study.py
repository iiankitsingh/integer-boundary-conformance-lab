"""Cross-engine timestamp interchange with integer UTC oracle."""
import argparse,csv,hashlib,importlib.resources,datetime as dt,math,tempfile,zoneinfo
from pathlib import Path
import pandas as pd
import polars as pl
import pyarrow as pa
import pyarrow.parquet as pq
import duckdb

zoneinfo.reset_tzpath(())
zoneinfo.ZoneInfo.clear_cache()
UTC=dt.timezone.utc; EPOCH=dt.datetime(1970,1,1,tzinfo=UTC)
ZONES=("America/New_York","Europe/London","Australia/Lord_Howe","Asia/Kathmandu","UTC")
TRANSITIONS={
 ZONES[0]:("2024-03-10T07:00:00","2024-11-03T06:00:00"),
 ZONES[1]:("2024-03-31T01:00:00","2024-10-27T01:00:00"),
 ZONES[2]:("2024-04-06T15:00:00","2024-10-05T15:30:00"),
 ZONES[3]:(),ZONES[4]:()
}
COMMON=("1969-12-31T23:59:59","1970-01-01T00:00:00","2024-01-01T00:00:00")
DELTAS=(-3600*10**9,-10**9,-1001,-1000,-999,-1,0,1,999,1000,1001,10**9,3600*10**9)
ENGINES=("arrow","pandas","polars","duckdb")
FACTORS={"s":10**9,"ms":10**6,"us":1000,"ns":1}

def ns_at(s):
    t=dt.datetime.fromisoformat(s).replace(tzinfo=UTC)-EPOCH
    return (t.days*86400+t.seconds)*10**9+t.microseconds*1000

def utc_dt(ns):
    sec,rem=divmod(ns,10**9)
    return EPOCH+dt.timedelta(seconds=sec,microseconds=rem//1000)

def scan_transitions(zone):
    tz=zoneinfo.ZoneInfo(zone)
    lo=ns_at("2024-01-01T00:00:00")//10**9
    hi=ns_at("2025-01-01T00:00:00")//10**9
    def offset(sec):return utc_dt(sec*10**9).astimezone(tz).utcoffset()
    result=[]; prev=offset(lo)
    for right in range(lo+3600,hi+1,3600):
        cur=offset(right)
        if cur!=prev:
            a,b=right-3600,right
            while b-a>1:
                mid=(a+b)//2
                if offset(mid)==prev:a=mid
                else:b=mid
            result.append(b*10**9)
        prev=cur
    return result

def make_values(zone):
    expected=list(map(ns_at,TRANSITIONS[zone]))
    assert scan_transitions(zone)==expected
    x=list(dict.fromkeys(ns_at(a)+d for a in (*TRANSITIONS[zone],*COMMON) for d in DELTAS))
    return x+[None]

def orig_table(values,zone):
    a=pa.array(values,type=pa.int64())
    return pa.table({"row_id":pa.array(range(len(values)),type=pa.int64()),"ts":a.cast(pa.timestamp("ns",tz=zone))})

def connection(zone="UTC"):
    con=duckdb.connect(":memory:");con.execute("SET threads=1");con.execute("SET TimeZone=?", [zone]);return con

def write_file(table,engine,path):
    if engine=="arrow":pq.write_table(table,path)
    elif engine=="pandas":table.to_pandas().to_parquet(path,engine="pyarrow",index=False)
    elif engine=="polars":pl.from_arrow(table).write_parquet(path)
    else:
        with connection() as c:
            c.from_arrow(table).write_parquet(str(path))

def arrow_extract(t):
    s=t["ts"].combine_chunks()
    return (t["row_id"].to_pylist(),s.type.unit,s.type.tz,
            [None if x is None else x*FACTORS[s.type.unit] for x in s.cast(pa.int64()).to_pylist()],
            s.to_pylist())

def read_file(path,engine):
    if engine=="arrow": return arrow_extract(pq.read_table(path))
    if engine=="pandas":
        t=pd.read_parquet(path,engine="pyarrow")
        s=t["ts"]; ty=s.dtype; ticks=s.array.asi8
        return (t["row_id"].tolist(),ty.unit,str(ty.tz) if ty.tz is not None else None,
                [None if pd.isna(v) else int(i)*FACTORS[ty.unit] for v,i in zip(s,ticks)],s.tolist())
    if engine=="polars":
        t=pl.read_parquet(path);s=t["ts"];ty=s.dtype
        return (t["row_id"].to_list(),ty.time_unit,ty.time_zone,
                [None if x is None else x*FACTORS[ty.time_unit] for x in s.cast(pl.Int64).to_list()],s.to_list())
    with connection() as c:
        t=c.execute("SELECT * FROM read_parquet(?)",[str(path)]).fetch_arrow_table()
    return arrow_extract(t)

def normalize_zone(z):
    return "UTC" if z in ("UTC","Etc/UTC","GMT","Etc/GMT") else z

def classify(v,a):
    if v==a:return "exact"
    if v is None or a is None:return "null_mismatch"
    floor=v//1000*1000
    trunc=(-1 if v<0 else 1)*(abs(v)//1000*1000)
    if a==floor and a==trunc:return "micro_floor_or_trunc"
    if a==floor:return "micro_floor"
    if a==trunc:return "micro_trunc"
    return "other"

def to_dict(path,rows):
    with path.open("w",newline="") as f:
        w=csv.DictWriter(f,fieldnames=list(rows[0]),lineterminator="\n");w.writeheader();w.writerows(rows)

def run(out):
    out.mkdir(exist_ok=True,parents=True); rows=[];summary=[];fixtures=[];db_control=[];hashes=[];files=[];integer_controls=[]
    with tempfile.TemporaryDirectory() as temp:
        folder=Path(temp)
        for i,z in enumerate(ZONES):
            ref=zoneinfo.ZoneInfo(z); path=importlib.resources.files("tzdata.zoneinfo").joinpath(*z.split("/"))
            hashes.append(dict(zone=z,tzdata_file_sha256=hashlib.sha256(path.read_bytes()).hexdigest()))
            vals=make_values(z); table=orig_table(vals,z)
            for j,v in enumerate(vals):
                if v is None: local=None
                else: local=utc_dt(v).astimezone(ref)
                fixtures.append(dict(zone=z,row_id=j,utc_ns=v,offset_seconds=None if local is None else int(local.utcoffset().total_seconds()),
                                     fold=None if local is None else local.fold,wall_microsecond=None if local is None else local.replace(tzinfo=None).isoformat()))
            for writer in ENGINES:
                file=folder/f"{i}-{writer}.parquet"
                write_file(table,writer,file)
                file_ids,file_unit,file_zone,file_vals,_=arrow_extract(pq.read_table(file))
                assert file_ids==list(range(len(vals)))
                for j,v in enumerate(vals):
                    files.append(dict(zone=z,writer=writer,row_id=j,original_ns=v,stored_ns=file_vals[j],classification=classify(v,file_vals[j]),file_zone=file_zone,file_unit=file_unit))
                for reader in ENGINES:
                    ids,unit,tz,actual,local=read_file(file,reader); assert sorted(ids)==list(range(len(vals)))
                    ordered={j:(v,a) for j,v,a in zip(ids,actual,local)}
                    counts={}; offset_checked=offset_pass=0; maxdiff=0
                    for j,v in enumerate(vals):
                        a,l=ordered[j]; status=classify(v,a);counts[status]=counts.get(status,0)+1
                        diff=None if v is None or a is None else a-v
                        if diff is not None:maxdiff=max(maxdiff,abs(diff))
                        expected_offset=observed_offset=None
                        if a is not None and normalize_zone(tz)==normalize_zone(z):
                            expected_offset=int(utc_dt(a).astimezone(ref).utcoffset().total_seconds())
                            observed_offset=int(l.utcoffset().total_seconds());offset_checked+=1;offset_pass+=int(expected_offset==observed_offset)
                        rows.append(dict(zone=z,writer=writer,reader=reader,row_id=j,original_ns=v,stored_ns=file_vals[j],read_ns=a,
                                         classification=status,file_unit=file_unit,file_zone=file_zone,read_unit=unit,read_zone=tz,
                                         expected_offset_seconds=expected_offset,observed_offset_seconds=observed_offset))
                    summary.append(dict(zone=z,writer=writer,reader=reader,rows=len(vals),exact=counts.get("exact",0),
                                        floor_or_trunc=counts.get("micro_floor_or_trunc",0),floor=counts.get("micro_floor",0),trunc=counts.get("micro_trunc",0),
                                        other=counts.get("other",0),null_mismatch=counts.get("null_mismatch",0),
                                        max_abs_ns_diff=maxdiff,file_type=f"{file_unit}:{file_zone}",read_type=f"{unit}:{tz}",
                                        label_literal_equal=tz==z,label_utc_alias_equal=normalize_zone(tz)==normalize_zone(z),
                                        offset_checked=offset_checked,offset_pass=offset_pass))
            # Explicitly timezone-free nanosecond timestamp control through DuckDB.
            separate=pa.table({"row_id":table["row_id"],"ts":pa.array(vals,type=pa.int64()).cast(pa.timestamp("ns"))})
            f=folder/f"{i}-control.parquet";write_file(separate,"duckdb",f)
            ids,unit,tz,actual,_=read_file(f,"duckdb")
            db_control.append(dict(zone=z,rows=len(vals),exact=sum(vals[j]==a for j,a in zip(ids,actual)),unit=unit,tz=tz))
            raw=folder/f"{i}-int.parquet"
            pq.write_table(pa.table({"row_id":table["row_id"],"ts":pa.array(vals,type=pa.int64())}),raw)
            for reader in ENGINES:
                if reader=="arrow": t=pq.read_table(raw);ids=t["row_id"].to_pylist();vv=t["ts"].to_pylist()
                elif reader=="pandas": t=pd.read_parquet(raw,dtype_backend="numpy_nullable");ids=t["row_id"].tolist();vv=[None if pd.isna(v) else int(v) for v in t["ts"]]
                elif reader=="polars": t=pl.read_parquet(raw);ids=t["row_id"].to_list();vv=t["ts"].to_list()
                else:
                    with connection() as c:t=c.execute("SELECT * FROM read_parquet(?)",[str(raw)]).fetch_arrow_table()
                    ids=t["row_id"].to_pylist();vv=t["ts"].to_pylist()
                integer_controls.append(dict(zone=z,reader=reader,rows=len(vals),exact=sum(v==vals[j] for j,v in zip(ids,vv))))
    for n,r in (("fixtures",fixtures),("timezone_hashes",hashes),("writer_cells",files),("reader_cells",rows),("matrix",summary),("duckdb_naive_control",db_control),("int64_control",integer_controls)):to_dict(out/(n+".csv"),r)

if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("--out",type=Path,default=Path("results"));a=p.parse_args();run(a.out)
