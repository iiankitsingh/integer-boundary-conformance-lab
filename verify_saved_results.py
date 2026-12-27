"""Read-only fixed-fixture verification of the original saved integer report."""
import argparse
from collections import Counter
import csv
from itertools import product
import json
from pathlib import Path

RESULTS = Path(__file__).resolve().parent / "results"
# Independently transcribed signed decimal fixture, in the published input order.
SIGNED = (9007199254740993, -9223372036854775808, 9007199254740992,
          9223372036854775807, -9007199254740993, -9007199254740992,
          0, 1, -1, 9007199254740994, -9223372036854775807,
          9223372036854775806, 9007199254740991, -9007199254740991,
          -9007199254740994, 9007199254740993, 9007199254740992,
          9223372036854775807, -9223372036854775808, 0)
FIXTURES = {"signed64": SIGNED,
            "nullable_signed64": SIGNED + (None, 9007199254740993, None, 9223372036854775807)}
ENGINES = ("numpy", "pandas", "polars", "duckdb")
OPERATIONS = ("construct", "sort", "dedup", "group_count", "csv", "parquet")
PARQUET = ("pandas", "polars", "duckdb")
DTYPES = dict(numpy="int64", pandas="Int64", polars="Int64", duckdb="BIGINT")
VERSIONS = dict(numpy="2.2.6", pandas="2.2.3", polars="1.31.0", duckdb="1.3.2", pyarrow="19.0.1")
MATRIX_FIELDS = ("engine", "fixture", "operation", "dtype", "status", "reason")
CROSS_FIELDS = ("fixture", "writer", "reader", "dtype", "storage_type", "status")
CONTROL = (9007199254740991, 9007199254740992, 9007199254740993,
           9007199254740994, 9007199254740995, -9007199254740992,
           -9007199254740993, -9007199254740994, None)


def require(condition, detail):
    if not condition:
        raise ValueError(detail)


def render(value):
    return None if value is None else str(value)


def sequences(values):
    """Arbitrary-integer oracle; group counts are counts of input rows."""
    nonnull = sorted(x for x in values if x is not None)
    distinct = list(dict.fromkeys(nonnull))
    if None in values:
        distinct.append(None)
    source = [render(x) for x in values]
    return {
        "construct": source, "csv": source, "parquet": source,
        "sort": [render(x) for x in nonnull] + [None] * values.count(None),
        "dedup": [render(x) for x in distinct],
        "group_count": [[render(x), str(values.count(x))] for x in distinct],
    }


def exact_json(actual, expected):
    # Canonical JSON preserves decimal strings, null, booleans and number types.
    return json.dumps(actual, sort_keys=True) == json.dumps(expected, sort_keys=True)


def indexed(rows, columns, expected, label):
    require(isinstance(rows, list) and all(isinstance(row, dict) for row in rows), f"Invalid {label} rows")
    keys = [tuple(row[c] for c in columns) for row in rows]
    require(len(set(keys)) == len(keys), f"Duplicate {label} key")
    require(set(keys) == set(expected), f"Missing/unexpected {label} keys")
    return dict(zip(keys, rows))


def matrix_expected():
    expected = {}
    for engine, fixture, operation in product(ENGINES, FIXTURES, OPERATIONS):
        key = (engine, fixture, operation)
        base = dict(engine=engine, fixture=fixture, operation=operation)
        if engine == "numpy" and fixture == "nullable_signed64":
            row = dict(base, dtype=None, status="NOT_APPLICABLE", reason="NumPy plain int64 has no native null representation")
        elif engine == "numpy" and operation == "parquet":
            row = dict(base, dtype=None, status="NOT_APPLICABLE", reason="NumPy has no native Parquet reader/writer")
        else:
            seq = sequences(FIXTURES[fixture])[operation]
            row = dict(base, dtype=DTYPES[engine], status="PASS", expected=seq, actual=seq)
        expected[key] = row
    return expected


def cross_expected():
    expected = {}
    for fixture, writer, reader in product(FIXTURES, PARQUET, PARQUET):
        seq = [render(x) for x in FIXTURES[fixture]]
        # DuckDB 1.3.2 returns the Python cursor descriptor NUMBER. It does
        # not replace the separately recorded Parquet field type int64.
        dtype = "NUMBER" if reader == "duckdb" else "Int64"
        expected[fixture, writer, reader] = dict(fixture=fixture, writer=writer, reader=reader,
            dtype=dtype, storage_type="int64", status="PASS", expected=seq, actual=seq)
    return expected


def rounded_binary64(value):
    """Nearest integer encoded by binary64, using exact ties-to-even arithmetic."""
    magnitude = abs(value)
    quantum = 1 << max(0, magnitude.bit_length() - 53)
    q, r = divmod(magnitude, quantum)
    if 2 * r > quantum or (2 * r == quantum and q % 2):
        q += 1
    result = q * quantum
    return -result if value < 0 else result


def control_expected():
    source = [x for x in CONTROL if x is not None]
    rounded = [rounded_binary64(x) for x in source]
    # In this small fixed magnitude range the archived binary64 repr is the
    # exact integral decimal with '.0'; no floating arithmetic is necessary.
    texts = [str(x) + ".0" for x in rounded]
    return dict(
        fixture=[render(x) for x in CONTROL],
        explicit_binary64=dict(source_distinct=len(set(source)), converted_distinct=len(set(rounded)),
            pairs=[[str(x), text, str(y)] for x, text, y in zip(source, texts, rounded)],
            classification="documented float conversion; not an integer-kernel defect"),
        pandas_default_csv=dict(dtype="float64", values=texts + [None], non_null_distinct=len(set(rounded)),
            classification="schema inference control; not a claim of integer-kernel defect"),
    )


def csv_parity(path, fields, rows):
    with path.open(newline="", encoding="utf-8") as handle:
        reader = csv.DictReader(handle)
        require(reader.fieldnames == list(fields), f"Unexpected CSV columns: {path.name}")
        recorded = list(reader)
    projected = [{k: "" if row.get(k) is None else str(row[k]) for k in fields} for row in rows]
    require(recorded == projected, f"CSV summary disagrees with JSON: {path.name}")


def verify(root=RESULTS):
    root = Path(root)
    report = json.loads((root / "results.json").read_text(encoding="utf-8"))
    require(isinstance(report, dict) and set(report) == {"environment", "fixtures", "rows", "parquet_interoperability", "float_control"}, "Unexpected report fields")
    require(exact_json(report["fixtures"], {k: [render(x) for x in v] for k, v in FIXTURES.items()}), "Fixture mismatch")
    environment = report["environment"]
    require(isinstance(environment, dict) and set(environment) == set(VERSIONS) | {"python", "platform", "os_release", "architecture"}, "Unexpected environment fields")
    require(all(environment[k] == v for k, v in VERSIONS.items()), "Engine-version metadata disagrees with fixed report")
    require(all(isinstance(v, str) and v.strip() for v in environment.values()), "Missing environment descriptor")

    matrix = matrix_expected()
    observed = indexed(report["rows"], ("engine", "fixture", "operation"), matrix, "typed matrix")
    for key, expected in matrix.items():
        require(exact_json(observed[key], expected), f"Typed matrix result disagrees with fixture/oracle: {key}")
    cross = cross_expected()
    observed_cross = indexed(report["parquet_interoperability"], ("fixture", "writer", "reader"), cross, "Parquet matrix")
    for key, expected in cross.items():
        require(exact_json(observed_cross[key], expected), f"Parquet matrix result disagrees with fixture/oracle: {key}")
    require(exact_json(report["float_control"], control_expected()), "Binary64/default-CSV control disagrees with fixed expectation")
    csv_parity(root / "matrix.csv", MATRIX_FIELDS, report["rows"])
    csv_parity(root / "parquet_interoperability.csv", CROSS_FIELDS, report["parquet_interoperability"])
    counts = Counter(r["status"] for r in observed.values())
    return dict(typed_pass=counts["PASS"], typed_not_applicable=counts["NOT_APPLICABLE"],
                parquet_pass=len(observed_cross), csv_summary_rows=len(observed) + len(observed_cross),
                source_distinct=8, explicit_binary64_distinct=6, pandas_default_csv_distinct=6)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--results", type=Path, default=RESULTS, help="Existing original-format report directory")
    args = parser.parse_args()
    try:
        print(json.dumps(verify(args.results), indent=2))
    except (OSError, ValueError, KeyError, TypeError) as exc:
        parser.exit(1, f"Saved-report verification failed: {exc}\n")
    print("Saved-report consistency only; no engine execution or underlying Parquet file verification.")


if __name__ == "__main__":
    main()
