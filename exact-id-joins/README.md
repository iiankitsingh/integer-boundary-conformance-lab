# Exact identifier joins: row-pair integrity under numeric conversion

Companion conformance study to [Exact integers in data pipelines](../README.md). A loss of distinct identifier values is not merely a rounding issue: it can change which records match in a join and inflate its output. We test actual pandas, Polars, DuckDB and PyArrow inner joins against independent arbitrary-precision Python integer and binary64 grouping oracles using only original invented identifiers.

## Design

Five fixtures have identical patterns of duplicate and unmatched keys, with nine consecutive integer identifiers near small values, both signs of 2^53, and both signed int64 endpoints. The left fixture has 12 rows (10 non-null), the right 13 (10 non-null); stable text row IDs make actual pair multiplicity observable. In the exact integer reference, every fixture has nine matched non-null row pairs.

The [pre-computation protocol](PROTOCOL.md) compares explicit int64 keys with an intentional prior float64 conversion, excluding null keys for that comparison. A separate native-default nullable int64 comparison and supported explicit null-safe comparisons distinguish null behavior from numeric representation. All row-pair identities are inspected, rather than just counts.

## Results

Each of the four engines produced the same following counts with explicitly typed non-null joins:

| Identifier fixture | Exact int64 pairs | Float64 pairs | Extra float64 matches | Missing exact matches |
|---|---:|---:|---:|---:|
| Small control | 9 | 9 | 0 | 0 |
| Positive 2^53 | 9 | 13 | 4 | 0 |
| Negative 2^53 | 9 | 14 | 5 | 0 |
| Upper signed int64 boundary | 9 | 100 | 91 | 0 |
| Lower signed int64 boundary | 9 | 100 | 91 | 0 |

At both signed boundaries the intentional binary64 conversion maps every non-null identifier in the fixture to a common floating-point number, so the join returns every 10×10 non-null pair, including 91 pairs that are unequal under the original integer schema. Explicit int64 preserves all nine actual match identities. This is expected numeric representation behavior, not a newly discovered engine bug.

With nulls retained, pandas' native merge matches nulls (15 pairs: nine non-null plus the 2×3 null pair product). The native Polars, DuckDB and PyArrow inner joins returned the nine non-null pairs. Explicit null-safe joins on pandas, Polars and DuckDB returned 15 pairs. PyArrow explicit native null-safe mode is not tested, rather than counted as a failure. Null policies must be specified when porting pipelines; neither default is universally wrong.

**75/75 actual join cases matched their declared representation and null policy oracle**: 20 explicitly typed non-null joins, 20 intentional float controls, 20 native-default typed joins, 15 explicit null-safe typed joins. Independent group-product reconstruction used original decimal strings and packed binary64 keys. Seven tests passed, including 1,024 exhaustive small combinations of duplicate/null/near-boundary keys and an additional cross-engine integer control. Successive runs reproduced JSON and CSV bytes exactly.

## Reproduce

Parent [requirements.lock](../requirements.lock), Python 3.12 with NumPy 2.2.6, pandas 2.2.3, Polars 1.31.0, DuckDB 1.3.2 and PyArrow 19.0.1. Tested on the same Mac M1 environment as the parent study. No network requests or external datasets required after dependencies are installed.

```sh
export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 POLARS_MAX_THREADS=1
python join_study.py --out fresh-results
python audit.py fresh-results
python -m unittest -v
```

[Pair-level evidence](results/evidence.json) (exact identifiers stored as decimal strings to preserve identity) and [case matrix](results/matrix.csv) report input dtypes, expected and actual row pairs, false/missing matches and outcomes. This narrow deterministic conformance study is not a throughput benchmark, a new library vulnerability, or proof of compatibility across all versions. No new license grant or third-party data. Prepared with automated development assistance; not peer reviewed.
