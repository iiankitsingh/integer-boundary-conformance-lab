"""Re-run signed and unsigned quantile fixtures under a chosen dependency set.

Use the same pinned protocol scripts in this directory. This produces local
evidence, with exact-rational per-row verification, without modifying the
original signed archives. See VERSION-REPLAY.md for the tested environments.
"""
import argparse
import csv
import json
from collections import Counter
from fractions import Fraction as F
from pathlib import Path

import study
from audit import STARTS, MULTISETS, QUANTILES, FIELDS, reference, rounded_binary64, VERSIONS

UNSIGNED_STARTS = {"small":10, "above_2p53":9007199254740984,
                   "across_2p63":9223372036854775800, "uint64_max":18446744073709551584}


def unsigned_data(engine, values, conn, nullable):
    if engine == "numpy":
        return study.np.array(values, dtype=study.np.uint64)
    if engine == "pandas":
        return study.pd.Series(values, dtype="UInt64" if nullable else "uint64")
    if engine == "polars":
        return study.pl.Series("x", values, dtype=study.pl.UInt64)
    if engine == "pyarrow":
        return study.pa.array(values, type=study.pa.uint64())
    if engine == "duckdb":
        conn.execute("CREATE OR REPLACE TABLE sample(x UBIGINT)")
        conn.executemany("INSERT INTO sample VALUES (?)", [(v,) for v in values])
        return conn
    raise ValueError(engine)


def verify(rows, starts):
    keys = set()
    for f, start in starts.items():
        for m, counts in MULTISETS.items():
            for e in VERSIONS:
                for nullable in ([False] if e == "numpy" else [False, True]):
                    for order in (["descending", "ascending"] if f == "small" and m == "nine" else ["descending"]):
                        for q in QUANTILES:
                            modes = ["disc", "cont"] if e == "duckdb" else ["lower", "higher", "linear"]
                            if not nullable and order == "descending":
                                modes += ["direct_lower"]
                            keys.update((f,m,e,nullable,order,q,mode) for mode in modes)
    lookup = {tuple(r[k] for k in FIELDS): r for r in rows}
    assert len(rows) == len(lookup) == len(keys)
    assert set(lookup) == keys
    for key, row in lookup.items():
        f,m,e,nullable,order,q,mode = key
        ref = reference({starts[f]+v:n for v,n in MULTISETS[m].items()}, F(q), mode)
        assert F(row["expected"]) == ref
        actual = F(row["actual"])
        nearest = rounded_binary64(ref)
        assert F(row["numeric_error"]) == actual-ref
        assert row["exact_match"] == (actual == ref)
        kind = row["representation"]
        assert kind in {"integer", "float"}
        if kind == "integer":
            assert actual.denominator == 1 and row["binary64_match"] is None
            status = "exact" if actual == ref else "integer_equal_to_rounded_binary64" if actual == nearest else "different"
        else:
            assert row["binary64_match"] == (actual == nearest)
            status = "exact" if actual == ref else "rounded_binary64" if actual == nearest else "different"
        assert row["status"] == status
        if mode == "direct_lower":
            assert kind == "integer" and actual == ref
    fields = ("expected", "actual", "representation", "status", "warning_categories")
    comparisons = 0
    for key, asc in lookup.items():
        if key[4] == "ascending":
            desc = lookup[(*key[:4], "descending", *key[5:])]
            assert all(asc[k] == desc[k] for k in fields)
            comparisons += 1
    assert comparisons == 150
    return dict(cases=len(rows), status=dict(Counter(r["status"] for r in rows)),
                direct_controls=sum(r["method"] == "direct_lower" for r in rows),
                order_controls=comparisons, warnings=sum(bool(r["warning_categories"]) for r in rows))


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", required=True, type=Path)
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=False)
    versions = {m.__name__:m.__version__ for m in (study.np, study.pd, study.pl, study.pa, study.duckdb)}
    aggregate = {"versions":versions}
    for name, starts in [("signed", STARTS), ("unsigned", UNSIGNED_STARTS)]:
        if name == "unsigned":
            study.BASES = UNSIGNED_STARTS
            study.make_data = unsigned_data
        rows = study.run()
        aggregate[name] = verify(rows, starts)
        with (args.out / (name+".csv")).open("w", newline="") as f:
            writer = csv.DictWriter(f, fieldnames=list(rows[0]), lineterminator="\n")
            writer.writeheader()
            writer.writerows(rows)
        (args.out / (name+"-summary.json")).write_text(json.dumps(study.summarize(rows), indent=2)+"\n")
    (args.out/"comparison.json").write_text(json.dumps(aggregate, indent=2)+"\n")
    print(json.dumps(aggregate, indent=2))


if __name__ == "__main__":
    main()
