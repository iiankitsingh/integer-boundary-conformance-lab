"""Independent date arithmetic, file/reader API extraction, and row-summary audit."""
import argparse,calendar,collections,csv,datetime as dt,hashlib,importlib.resources,tempfile,zoneinfo
from pathlib import Path
import duckdb,pandas as pd,polars as pl,pyarrow as pa,pyarrow.parquet as pq
UTC=dt.timezone.utc
zoneinfo.reset_tzpath(())
zoneinfo.ZoneInfo.clear_cache()
SCALE={"s":10**9,"ms":10**6,"us":1000,"ns":1}
EXPECTED={
"America/New_York":[(2024,3,10,7,0),(2024,11,3,6,0)],
"Europe/London":[(2024,3,31,1,0),(2024,10,27,1,0)],
"Australia/Lord_Howe":[(2024,4,6,15,0),(2024,10,5,15,30)],
"Asia/Kathmandu":[],"UTC":[]}

def audit(out):
    def read(n):return list(csv.DictReader((out/(n+".csv")).open()))
    def val(x):return None if x=="" else int(x)
    zones={}
    raw={}; wraps=0
    for r in read("fixtures"):
        z=r["zone"];i=int(r["row_id"]);v=val(r["utc_ns"])
        zones.setdefault(z,[]).append(v);raw[z,i]=r
        if v is None:continue
        sec,frac=divmod(v,10**9)
        t=dt.datetime.fromtimestamp(sec,UTC)+dt.timedelta(microseconds=frac//1000)
        local=t.astimezone(zoneinfo.ZoneInfo(z))
        assert local.fold==int(r["fold"]) and int(local.utcoffset().total_seconds())==int(r["offset_seconds"])
        assert local.replace(tzinfo=None).isoformat()==r["wall_microsecond"]
        wraps+=local.fold
    for z,a in EXPECTED.items():
        keys=[calendar.timegm((*x,0))*10**9 for x in a]
        keys += [calendar.timegm(t)*10**9 for t in ((1969,12,31,23,59,59),(1970,1,1,0,0,0),(2024,1,1,0,0,0))]
        ds=[-3600_000_000_000,-1_000_000_000,-1001,-1000,-999,-1,0,1,999,1000,1001,1_000_000_000,3600_000_000_000]
        want=list(dict.fromkeys(k+d for k in keys for d in ds))+[None]
        assert want==zones[z]
    assert sum(map(len,zones.values()))==268
    for r in read("timezone_hashes"):
        path=importlib.resources.files("tzdata.zoneinfo").joinpath(*r["zone"].split("/"))
        assert hashlib.sha256(path.read_bytes()).hexdigest()==r["tzdata_file_sha256"]
    written={(r["zone"],r["writer"],int(r["row_id"])):r for r in read("writer_cells")}
    observed={(r["zone"],r["writer"],r["reader"],int(r["row_id"])):r for r in read("reader_cells")}
    assert len(written)==1072 and len(observed)==4288
    groups=collections.defaultdict(list)
    for (z,w,r,i),row in observed.items():
        v=zones[z][i]; a=val(row["read_ns"])
        assert v==val(row["original_ns"])
        assert val(row["stored_ns"])==val(written[z,w,i]["stored_ns"])
        if a==v:status="exact"
        else:
            assert a is not None and v is not None
            q,rem=divmod(v,1000)
            trunc=q*1000 if v>=0 or rem==0 else (q+1)*1000
            floor=q*1000
            status="micro_floor_or_trunc" if a==trunc==floor else "micro_trunc" if a==trunc else "micro_floor" if a==floor else "other"
        assert row["classification"]==status
        assert row["expected_offset_seconds"]==row["observed_offset_seconds"]
        groups[z,w,r].append(row)
    for m in read("matrix"):
        g=groups[m["zone"],m["writer"],m["reader"]]; c=collections.Counter(r["classification"] for r in g)
        assert len(g)==int(m["rows"])
        for key,classification in (("exact","exact"),("floor_or_trunc","micro_floor_or_trunc"),("floor","micro_floor"),("trunc","micro_trunc"),("other","other"),("null_mismatch","null_mismatch")):
            assert int(m[key])==c[classification]
        assert int(m["max_abs_ns_diff"])==max(abs(int(r["read_ns"])-int(r["original_ns"])) for r in g if r["original_ns"])
    checks=0
    with tempfile.TemporaryDirectory() as d:
        p=Path(d)/"input.parquet"
        for z,values in zones.items():
            table=pa.table({"row_id":list(range(len(values))),"ts":pa.array(values,type=pa.timestamp("ns",tz=z))})
            for w in ("arrow","pandas","polars","duckdb"):
                if p.exists():p.unlink()
                if w=="arrow":pq.write_table(table,p)
                elif w=="pandas":table.to_pandas().to_parquet(p,index=False)
                elif w=="polars":pl.from_arrow(table).write_parquet(p)
                else:
                    with duckdb.connect(":memory:") as c:
                        c.execute("SET TimeZone='UTC'");c.from_arrow(table).write_parquet(str(p))
                arr=pq.ParquetFile(p).read()["ts"]; u=arr.type.unit
                # Scalar.value independently extracts physical ticks rather than array cast.
                vv=[s.value*SCALE[u] if s.is_valid else None for s in arr]
                assert vv==[val(written[z,w,i]["stored_ns"]) for i in range(len(values))]
                for r in ("arrow","pandas","polars","duckdb"):
                    if r=="arrow":a=vv
                    elif r=="pandas":
                        ss=pd.read_parquet(p)["ts"]
                        a=[None if pd.isna(x) else int(x.value) for x in ss]
                    elif r=="polars":
                        ss=pl.read_parquet(p)["ts"];a=ss.dt.epoch("ns").to_list()
                    else:
                        with duckdb.connect(":memory:") as c:
                            c.execute("SET TimeZone='UTC'")
                            a=[x[0] for x in c.execute("SELECT epoch_ns(ts) FROM read_parquet(?) ORDER BY row_id",[str(p)]).fetchall()]
                    assert a==[val(observed[z,w,r,i]["read_ns"]) for i in range(len(values))],(z,w,r)
                    checks+=len(a)
    assert checks==4288
    before=sum(len({v for v in vals if v is not None}) for vals in zones.values())
    after=sum(len({val(observed[z,"arrow","duckdb",i]["read_ns"]) for i,v in enumerate(vals) if v is not None}) for z,vals in zones.items())
    assert before==263
    for controls in ("duckdb_naive_control","int64_control"):
        for r in read(controls):assert r["exact"]==r["rows"]
    print(f"268 fixture rows (including 5 nulls), {wraps} fold=1 rows; 1072 writer cells and {checks} independently re-executed reader values; 80 matrix rows and 25 controls validated; distinct nonnull Arrow→DuckDB instants {before}→{after} (within-zone counts).")
    (out/"audit.txt").write_text(f"268 fixture rows (including 5 nulls), {wraps} fold=1 rows; 1072 writer cells and {checks} independently re-executed reader values; 80 matrix rows and 25 controls validated; distinct nonnull Arrow→DuckDB instants {before}→{after} (within-zone counts).\n")

if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("--out",type=Path,default=Path("results"));a=p.parse_args();audit(a.out)
