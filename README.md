# Exact integers in data pipelines
## A reproducible boundary-case conformance study

**Portfolio research artifact for Ankit Singh.** Original synthetic fixtures, prepared with automated development assistance. This is a small engineering conformance study, not a published academic result, a performance benchmark, or a claim of a novel library defect.

### Follow-up research

- [Unsigned interoperability](unsigned-interoperability/README.md): 32 cross-engine uint64 Parquet round trips and eight mixed-schema cases, including exact coercion checks.
- [Exact identifier joins](exact-id-joins/README.md): 75 actual cross-engine join cases; explicitly typed integers preserve row-pair identity, while deliberate binary64 conversion can add false matches.

### Research question

Can explicitly typed signed 64-bit integers survive common tabular operations and file boundaries without silent changes to their values or identity? What changes if a pipeline converts the same class of keys to floating point? Such mistakes matter when an identifier is used for a join, a duplicate check or group counts, even though it is not a quantity that needs arithmetic.

### Environment and reproducibility

Executed on Apple M1, 8 GB RAM, 8 logical CPU cores, arm64 macOS (Darwin 27.2.0), CPython 3.12.15. Pinned versions: NumPy 2.2.6, pandas 2.2.3, Polars 1.31.0, DuckDB 1.3.2 and PyArrow 19.0.1. These releases were chosen for available binary wheels and compatibility, not because they are necessarily the latest. Exact transitive versions are in `requirements.lock`. No external datasets or model calls are used.

From the extracted study directory, use a new Python 3.12 virtual environment:

```sh
python3.12 -m venv .venv
. .venv/bin/activate
python -m pip install --only-binary=:all: -r requirements.lock
export OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 POLARS_MAX_THREADS=1
python study.py
python -m unittest -v test_study.py
```

The base matrix uses literal Polars file reads for the exact files written by each engine, including temporary folders with spaces or brackets. A regression test exercises all typed and cross-reader cases in a bracketed temporary folder. This does not change the fixed fixtures or original numerical results.

On Windows, use equivalent activation and environment variable syntax. The supplied run is Mac-only, and other platforms may have different wheel availability. Installation requires access to the Python package index; after installation the study runs locally with no network-dependent inputs. The DuckDB session limits execution to one thread. These are resource limits, not performance measurements.

### Method

The source is `study.py`. It defines 20 non-null rows, including 15 distinct exact signed integers, with duplicates, negative and positive integers, values at and adjacent to ±2^53, and both signed int64 endpoints (−2^63 and 2^63−1). The second fixture has 24 rows with 2 nulls and 16 distinct groups including null. All are invented IDs.

1. Python arbitrary-precision integers provide the oracle. For sorting and deduplication, nulls sort last; for grouping, null forms one group. Counts are row counts, not non-null value counts.
2. The typed matrix checks initial construction, sorting, deduplication, grouping with counts, CSV and Parquet round-trips. Each applicable result is compared element by element against the oracle. CSV specifies integer dtype/schema and a null token where relevant. DuckDB preserves a separate row ID for file round-trips.
3. NumPy uses native int64; pandas uses nullable Int64; Polars uses Int64; DuckDB declares BIGINT. Missing values are compared only where a native null-capable integer representation exists. NumPy plain int64 is not a nullable column and NumPy has no native Parquet API; these seven combinations are excluded rather than counted as failures.
4. A second matrix writes each fixture to Parquet with pandas, Polars and DuckDB; reads every file with all three engines, nine combinations per fixture; checks the stored field's int64 type with PyArrow, restores row order with row IDs, and compares actual values with the oracle. pandas reads with the nullable dtype backend explicitly.
5. A separate eight-integer fixture near ±2^53 is intentionally converted to binary64, and a CSV with the same eight unique integers plus a null is read with pandas' default dtype inference. These are negative controls, not failures of the explicitly typed integer implementations.

Integer values and counts in raw JSON are decimal strings so a JSON viewer using JavaScript numbers cannot itself destroy the evidence. Floats in a typed result are represented as tagged values, so a numerically equal float cannot accidentally compare equal to an integer. The raw file records every expected and actual sequence. The categorical outcome counts below describe only these fixed cases; there is no random sample, confidence interval or claim about a wider population.

### Results

| Engine | Typed cases passed | Not applicable |
|---|---:|---:|
| NumPy | 5 | 7 |
| pandas | 12 | 0 |
| Polars | 12 | 0 |
| DuckDB | 12 | 0 |
| Total | 41 | 7 |

All 41 applicable typed operations passed. The separate Parquet interoperability matrix passed 18/18 cases across three writers, three readers and two fixtures. All six writer/fixture files checked across the 18 reader combinations had an int64 field. In total, 59 applicable comparisons passed; 7 combinations were marked not applicable. Six independent regression tests passed. The JSON and both summary CSV files were regenerated, and SHA-256 comparison confirmed all three outputs were byte-identical across the two successive runs on this machine.

**Finding 1: preserving explicit integer schemas was effective in this fixture.** The four engines returned the oracle values on all tested applicable paths, including when representing signed int64 endpoints. The 18/18 cross-engine checks support a narrow practical conclusion: explicitly integer-typed Parquet interoperability worked on these particular versions and two fixtures. It does not establish compatibility with all production files or versions.

**Finding 2: lossy conversion can change entity identity without an exception.** Converting eight distinct near-boundary integer values to NumPy float64 reduced their distinct count to six. Specifically, 9007199254740992 and 9007199254740993 became the same binary64 value; the analogous negative pair also collapsed. One additional value rounded upward. In the separate pandas default CSV inference control, the column became float64, and the same eight distinct non-null values became six. A later deduplication can therefore silently conflate identifiers. This was expected documented numeric representation and dtype inference behavior, not a discovered library bug. The positive controls for explicit integer dtypes and file schemas passed.

### Verify the saved report offline

The original fixed signed-int64 report can also be checked without installing any of the five data-engine libraries, running the engine matrix, or rewriting the report files:

```sh
python3 -S verify_saved_results.py
python3 -S -m unittest -v test_verify_saved_results.py
```

This read-only checker independently transcribes the fixed fixture and reconstructs the sorted values, deduplicated values, row counts by group, and exact integer/null sequences using Python integer arithmetic. It verifies all 48 unique typed operation keys (41 applicable passes and seven documented NumPy exclusions), 18 unique Parquet writer/reader keys, recorded dtypes/statuses and storage type, and all 66 rows across both CSV summaries against the JSON. A separate integer-only ties-to-even calculation checks the original binary64 negative control, including each rounded value and the eight-to-six distinct-count change, plus the saved pandas default-CSV inference control. The DuckDB 1.3.2 cross-reader cursor descriptor `NUMBER` is checked as recorded, separately from the required `int64` Parquet field. Fixed engine version metadata is checked; other platform labels need only be present. Fourteen tests include report-copy consistency failures, and the verifier works with Python site-packages disabled. Use `--results /path/to/copy` to check a separate original-format report directory.

This is a consistency check of **recorded evidence**, not authentication of how it was generated or inspection of the original temporary Parquet files. It covers only the original signed64 matrix and its controls, not later extensions, different engine versions, or a new engine run. The existing frozen results are unchanged.

Independent Apple silicon check (27 December 2026): the standard-library checker and all 14 offline controls passed on the original archived report; the seven existing pinned-engine tests also passed separately. All three saved result file hashes remain unchanged.

### Evidence

- `results/results.json`: versions, fixtures, individual expected and actual sequences, type metadata, statuses, interoperability comparisons, and float negative control.
- `results/matrix.csv`: readable typed operation matrix.
- `results/parquet_interoperability.csv`: writer/reader matrix.
- `test_study.py`: declared fixture, oracle and type-sensitive canonicalization tests, full typed matrix, interoperability and negative control checks.
- `requirements.lock`: captured dependency versions.

### Limitations and next engineering steps

This is deterministic conformance testing of small invented data on one machine, not a stress test, throughput comparison, memory benchmark, or statistical performance evaluation. Engines differ in output representation and null semantics; the study normalizes only the explicitly defined comparable behavior. We do not test unsigned integer boundaries, overflowing arithmetic or sums, joins, mixed schemas, distributed execution, different backend versions, compressed file variants, mask-based NumPy representations, or every CSV dialect. This study reports no new upstream defect and does not support general claims that one dataframe engine is better than another.

For a data pipeline containing identifier columns, define types at ingestion, preserve integer types through transformations, avoid inferring float from missing values, and verify both stored types and values with boundary fixtures and stable row IDs. If identifiers are arbitrary-width, textual IDs and validation at schema boundaries may be preferable to int64. A legitimate follow-up could test typed joins and unsigned 64-bit keys with additional pinned versions and stronger cross-platform coverage.

### Primary references

- [Pandas nullable integer documentation, 2.2](https://pandas.pydata.org/pandas-docs/version/2.2/user_guide/integer_na.html): documents precision risks when nullable integer IDs become floating point and recommends explicit dtype.
- [NumPy scalar types, 2.2](https://numpy.org/doc/2.2/reference/arrays.scalars.html): fixed-width numeric scalar types.
- [Python floating-point representation](https://docs.python.org/3/tutorial/floatingpoint.html): binary fractions and 53-bit precision.
- [DuckDB numeric data types](https://duckdb.org/docs/stable/sql/data_types/numeric): signed integer schema types.

### Follow-up: real retail invoice arithmetic

[Retail exact decimal aggregation](retail-exact-decimal-aggregation/README.md) tests 541,909 source invoice lines and 25,900 distinct groups. All 127,516 typed-engine comparisons matched exact arithmetic; binary64 produced no rounded-penny differences on this corpus while binary32 differed in four groups. Eight tests and a complete Mac replay reproduced the aggregate outputs byte-for-byte. Only aggregate results and a pinned public-source fetcher are included, not the source workbook or transaction records. No financial/accounting advice or upstream-defect claim.

### Follow-up: timestamp precision and timezone interchange

[Timestamp interchange audit](timestamp-interchange/README.md) checks 4,288 values across eighty actual pinned Parquet writer/reader paths and five IANA zones. All 2,412 checks outside DuckDB preserve the exact instant; the seven combinations involving DuckDB 1.3.2 quantize some aware instants to microseconds, consistent with that historical representation. Integer UTC control: 1,072/1,072 exact. Six tests and byte-identical Mac replay passed. Version-specific documented behavior, not an upstream defect. [DuckDB 2.0.1 follow-up](timestamp-interchange/duckdb-version-comparison/README.md): all 4,288 reader checks exact, all 882 older quantizations eliminated; label preservation remains a separate concern. Six tests and complete Mac replay passed.

### Follow-up: variance translation and order sensitivity

[Variance offset conformance](variance-offset-conformance/README.md) verifies 8,640 actual engine calculations against an exact represented-input rational oracle. On the frozen synthetic stress fixtures, known-offset exact centering eliminated all threshold exceedances. Six tests and independent Mac audit passed with minor platform-dependent raw threshold differences documented. This is version-specific numerical evidence, not a general engine ranking or production recommendation.

### Follow-up: signed integer reduction overflow

[Signed-int64 aggregate conformance](signed-sum-overflow/README.md) checks 976 scalar/grouped synthetic cases across the five pinned engines. Native numeric checks returned 288 exact and 136 signed modular results; explicit widening returned 424/424 exact. Empty/all-null conventions and NumPy-null non-applicable cases are separate. Eight tests, an independent Decimal/modular oracle and byte-identical cloud replay passed. Version-specific documented/observed numerical behavior; no new defect or performance claim.

### Follow-up: null/NaN Parquet interchange

[Null and present NaN interchange audit](null-nan-interchange/README.md) compares 120 end-to-end Parquet writer/read/rewrite paths across two DuckDB releases (800 tagged row paths). Default pandas NumPy-backed reads collapse null and NaN in memory; Arrow-backed paths preserve the distinction. DuckDB 2.0.1 eliminates all 16 observed old-version signed-zero changes on these fixtures. Six tests, two exact replays per environment and independent aggregate verification. Synthetic version-specific conformance only.
