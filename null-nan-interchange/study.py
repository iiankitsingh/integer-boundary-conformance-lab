"""Compare distinct null and NaN states across ordinary Parquet pipelines."""
import argparse
import hashlib
import json
import math
import os
import tempfile
from pathlib import Path
import platform
import sys
from collections import Counter

import duckdb
import numpy as np
import pandas as pd
import polars as pl
import pyarrow as pa
import pyarrow.parquet as pq

FIXTURES = {
    "mixed": [None, float("nan"), -0., 0., float("inf"), -float("inf"), 1.25, -3.5, None, float("nan")],
    "all_missing": [None, float("nan"), None, float("nan")],
    "finite_control": [-0., 0., 1.25, -3.5, float("inf"), -float("inf")],
}
WRITERS = ("arrow", "pandas-arrow", "polars", "duckdb")
READERS = ("arrow", "pandas-arrow", "pandas-numpy", "polars", "duckdb")


def tag(value):
    if value is None or value is pd.NA:
        return "null"
    x = float(value)
    if math.isnan(x):
        return "nan"
    if math.isinf(x):
        return "+inf" if x > 0 else "-inf"
    return x.hex()


def arrow_table(values):
    return pa.table({"row_id": pa.array(range(len(values)), type=pa.int64()),
                     "measurement": pa.array(values, type=pa.float64(), from_pandas=False)})


def row_tags(ids, values):
    return [{"id": int(i), "state": tag(v)} for i, v in zip(ids, values, strict=True)]


def arrow_rows(table):
    return row_tags(table["row_id"].to_pylist(), table["measurement"].to_pylist())


def sql_path(path):
    return "'" + str(path).replace("'", "''") + "'"


def duck_write(con, table, path):
    con.register("fixture_table", table)
    try:
        con.execute(f"COPY (SELECT row_id, measurement FROM fixture_table ORDER BY row_id) TO {sql_path(path)} (FORMAT PARQUET)")
    finally:
        con.unregister("fixture_table")


def first_write(engine, table, path, con):
    if engine == "arrow":
        pq.write_table(table, path)
    elif engine == "pandas-arrow":
        table.to_pandas(types_mapper=pd.ArrowDtype).to_parquet(path, index=False, engine="pyarrow")
    elif engine == "polars":
        pl.from_arrow(table).write_parquet(path)
    elif engine == "duckdb":
        duck_write(con, table, path)
    else:
        raise ValueError(engine)


def read_and_rewrite(engine, first, second, con):
    if engine == "arrow":
        t = pq.read_table(first); rows = arrow_rows(t); pq.write_table(t, second)
        dtype = str(t.schema.field("measurement").type)
    elif engine in ("pandas-arrow", "pandas-numpy"):
        opts = {"dtype_backend": "pyarrow"} if engine == "pandas-arrow" else {}
        t = pd.read_parquet(first, engine="pyarrow", **opts)
        rows = row_tags(t["row_id"].tolist(), t["measurement"].tolist())
        dtype = str(t["measurement"].dtype)
        t.to_parquet(second, index=False, engine="pyarrow")
    elif engine == "polars":
        t = pl.read_parquet(first); rows = row_tags(t["row_id"].to_list(), t["measurement"].to_list()); dtype = str(t.schema["measurement"])
        t.write_parquet(second)
    elif engine == "duckdb":
        result = con.execute("SELECT row_id, measurement FROM read_parquet(?) ORDER BY row_id", [str(first)]).fetchall()
        rows = row_tags([x[0] for x in result], [x[1] for x in result]); dtype = "DOUBLE"
        con.execute(f"COPY (SELECT row_id, measurement FROM read_parquet({sql_path(first)}) ORDER BY row_id) TO {sql_path(second)} (FORMAT PARQUET)")
    else:
        raise ValueError(engine)
    return rows, dtype


def transitions(a, b):
    assert len(a) == len(b), (len(a), len(b))
    assert [x["id"] for x in a] == [x["id"] for x in b]
    return dict(sorted(Counter(x["state"]+" -> "+y["state"] for x,y in zip(a,b,strict=True)).items()))


def run(directory):
    records = []
    con = duckdb.connect(":memory:"); con.execute("SET threads=1")
    try:
        for name, vals in FIXTURES.items():
            table = arrow_table(vals); expected = row_tags(range(len(vals)), vals)
            assert arrow_rows(table) == expected
            for writer in WRITERS:
                first = directory / f"{name}-{writer}.parquet"
                first_write(writer, table, first, con)
                f = pq.read_table(first); first_rows = arrow_rows(f)
                for reader in READERS:
                    second = directory / f"{name}-{writer}-{reader}.parquet"
                    memory, dtype = read_and_rewrite(reader, first, second, con)
                    s = pq.read_table(second); final = arrow_rows(s)
                    records.append({"fixture":name,"writer":writer,"reader":reader,
                                    "source":expected,"first_file":first_rows,"reader_memory":memory,"second_file":final,
                                    "first_arrow_type":str(f.schema.field("measurement").type),"reader_dtype":dtype,
                                    "second_arrow_type":str(s.schema.field("measurement").type),
                                    "first_transitions":transitions(expected,first_rows),
                                    "read_transitions":transitions(first_rows,memory),
                                    "rewrite_transitions":transitions(memory,final),
                                    "end_to_end_transitions":transitions(expected,final)})
    finally:
        con.close()
    return records


def summarize(records):
    summary = {}
    for reader in READERS:
        rs = [r for r in records if r["reader"] == reader]
        d = {"cases":len(rs),"rows":sum(len(r["source"]) for r in rs)}
        for name, src, dst in [("first", "source", "first_file"), ("memory", "first_file", "reader_memory"), ("rewrite", "reader_memory", "second_file"), ("end_to_end", "source", "second_file")]:
            d[name+"_exact_cases"] = sum(r[src] == r[dst] for r in rs)
            d[name+"_exact_rows"] = sum(sum(a==b for a,b in zip(r[src],r[dst],strict=True)) for r in rs)
        summary[reader] = d
    return summary


def main():
    p = argparse.ArgumentParser();p.add_argument("--out",type=Path,required=True);args=p.parse_args()
    with tempfile.TemporaryDirectory(prefix="nan-null-") as directory:
        cases = run(Path(directory))
    result={"protocol_sha256":hashlib.sha256(Path(__file__).with_name("PROTOCOL.md").read_bytes()).hexdigest(),
            "versions":{"python":platform.python_version(),"platform":platform.machine(),"numpy":np.__version__,"pandas":pd.__version__,"arrow":pa.__version__,"polars":pl.__version__,"duckdb":duckdb.__version__},
            "records":cases,"summary":summarize(cases)}
    args.out.write_text(json.dumps(result,sort_keys=True,indent=2,allow_nan=False)+"\n")

if __name__ == "__main__":main()
