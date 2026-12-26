"""Use SQL native logical types and epoch_ns, across both runtime versions."""
import csv,argparse,tempfile
from pathlib import Path
import pyarrow as pa, pyarrow.parquet as pq, duckdb
def read_fixture(path):
    rows={}
    for r in csv.DictReader(path.open()):
        rows.setdefault(r['zone'],[]).append(None if r['utc_ns']=='' else int(r['utc_ns']))
    return rows
def run(fixture,out):
    allrows=[]
    with tempfile.TemporaryDirectory() as d:
        p=Path(d)/"test.parquet"
        for zone,values in read_fixture(fixture).items():
            t=pa.table({"row_id":list(range(len(values))),"ts":pa.array(values,type=pa.timestamp("ns",tz=zone))})
            pq.write_table(t,p)
            for session in ("UTC",zone):
                with duckdb.connect(":memory:") as c:
                    c.execute("SET threads=1")
                    c.execute("SET TimeZone=?", [session])
                    c.register("source_table",t)
                    for source in ("arrow","parquet"):
                        q="source_table" if source=="arrow" else "read_parquet(?)"
                        query=f"SELECT row_id, typeof(ts), epoch_ns(ts), CAST(ts AS VARCHAR) FROM {q} ORDER BY row_id"
                        rows=c.execute(query,[str(p)] if source=="parquet" else []).fetchall()
                        assert [r[0] for r in rows]==list(range(len(values)))
                        assert all(r[2] is not None if values[r[0]] is not None else r[2] is None for r in rows)
                        allrows.append(dict(duckdb=duckdb.__version__,zone=zone,session=session,source=source,
                                            sql_type=rows[0][1],rows=len(rows),exact=sum(r[2]==values[r[0]] for r in rows),
                                            distinct=len({r[2] for r in rows if r[2] is not None}),first_rendered=rows[0][3]))
                if zone=="UTC":break
    with out.open("w",newline="") as f:
        w=csv.DictWriter(f,fieldnames=list(allrows[0]),lineterminator="\n");w.writeheader();w.writerows(allrows)
if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("fixture",type=Path);p.add_argument("out",type=Path);a=p.parse_args();run(a.fixture,a.out)
