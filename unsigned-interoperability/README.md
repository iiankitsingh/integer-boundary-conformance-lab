# Full-range unsigned identifiers: Parquet interchange and mixed-schema promotion

Companion to the [integer boundary conformance lab](../README.md) and [exact identifier joins](../exact-id-joins/README.md). A typed unsigned 64-bit identifier can represent values above the signed 64-bit maximum. The question is whether that range survives common file interchange and what happens when signed and unsigned tables are concatenated. This is a narrow reproducible conformance study using invented identifiers, not real customer records, a benchmark of speed, or a new library defect.

## Design

Two matched fixtures: 12 non-null rows with adjacent values near 2^53, 2^63 and 2^64−1, including a duplicate; the nullable variant adds two nulls. Four writers and four readers use actual pandas, Polars, DuckDB and PyArrow APIs and explicitly typed unsigned 64-bit keys. File metadata is checked through PyArrow; stable row IDs and type-sensitive canonical values are compared element-by-element. See [frozen protocol](PROTOCOL.md).

### Results: explicitly typed Parquet

Every writer → reader combination preserves the unsigned Parquet schema and exact row-level values for both fixtures.

| Writer / reader | pandas | Polars | DuckDB | PyArrow |
|---|---:|---:|---:|---:|
| pandas | 2/2 | 2/2 | 2/2 | 2/2 |
| Polars | 2/2 | 2/2 | 2/2 | 2/2 |
| DuckDB | 2/2 | 2/2 | 2/2 | 2/2 |
| PyArrow | 2/2 | 2/2 | 2/2 | 2/2 |

**32/32 typed round trips pass**, including the unsigned maximum 18,446,744,073,709,551,615 and null masks. This holds for the pinned tested versions, not every possible file or conversion path.

### Results: native signed/unsigned common-type inference

Concatenating four signed values and four unsigned values probes a different operation. The combined exact range cannot fit in either signed int64 or uint64 alone.

| Engine | Native output | Exact mathematical values |
|---|---|---:|
| pandas concat | Float64 | 5/8 |
| Polars vertical_relaxed | Float64 | 5/8 |
| DuckDB UNION ALL | HUGEINT | 8/8 |
| PyArrow permissive concat | Rejected: out-of-range integer | Not applicable |

Pandas and Polars convert three values to nearby binary64 representations; exact binary-ratio comparison exposes the difference rather than rounding back to an integer. DuckDB's wider integer type retains all eight in this fixture. PyArrow rejects native concatenation because the chosen integer range cannot contain the supplied values; the rejection is not a silent loss of identity. Explicitly representing identifiers as decimal text preserves all eight values across all four engines, which is suitable for identity transport if arithmetic is not required without a separate validated conversion.

These are observable native coercion and error behaviors, not claims of upstream vulnerabilities or defects. Schema selection depends on the semantic role of the column and later operations.

## Reproduce

Python 3.12 and the parent's pinned [requirements.lock](../requirements.lock), NumPy 2.2.6, pandas 2.2.3, Polars 1.31.0, DuckDB 1.3.2 and PyArrow 19.0.1. Tested on the Mac M1 with single-thread constraints. No network or external dataset required after dependencies are installed.

```sh
export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 POLARS_MAX_THREADS=1
python study.py --out fresh-results
python audit.py fresh-results
python -m unittest -v
```

[Full type-sensitive evidence](results/evidence.json), [Parquet matrix](results/parquet_matrix.csv), [mixed-schema matrix](results/mixed_matrix.csv). Seven controls, independent literal decimal/binary-ratio audit and exact two-run output replay passed. No new code or data license grant. Prepared with automated development assistance; not peer reviewed.
