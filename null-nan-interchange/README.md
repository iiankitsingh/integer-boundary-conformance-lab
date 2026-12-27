# Null versus present NaN through Parquet interchange

A narrow original synthetic data-pipeline conformance extension. A validity null and a present IEEE binary64 NaN carry different information in a nullable floating-point array, even when a downstream application chooses to treat them both as missing. We test their preservation alongside finite nonzero values, signed zeros and infinities. No real records, external datasets, credentials, model calls, performance claims or security findings are involved.

## Design

The [frozen protocol](PROTOCOL.md) specifies three fixtures with 20 rows in total. Four first-stage writers (Arrow, pandas with Arrow-backed nullable dtype, Polars, DuckDB) produce actual Parquet files from the same explicit Arrow float64 array. Five read/rewrite implementations (Arrow, pandas Arrow-backed, pandas default NumPy-backed, Polars, DuckDB) read each file, expose the native in-memory state, and write a second actual Parquet file. Arrow independently reads both files. We track each stable row ID and use tagged states: null, NaN, infinities and exact binary64 hex representations, including zero sign. NaN payload bits are deliberately not compared.

The primary matrix spans 60 complete writer/reader/fixture paths, 400 end-to-end row paths and 1,600 stage-level row comparisons. Repetitions of a first-stage write in distinct reader paths are not independent write events. A separately [frozen version comparison](VERSION-COMPARISON.md) repeats the identical matrix with DuckDB 2.0.1 rather than 1.3.2, using the parent study's two pinned environments (Python 3.12.16, NumPy 2.2.6, pandas 2.2.3, Polars 1.31.0, Arrow 19.0.1, Linux x86_64).

## Results

| Reader/rewrite | 1.3.2 DuckDB matrix: exact rows / 80 | 2.0.1 DuckDB matrix: exact rows / 80 |
| --- | ---: | ---: |
| PyArrow | 78 | 80 |
| pandas Arrow-backed | 78 | 80 |
| pandas default NumPy-backed | 66 | 68 |
| Polars | 78 | 80 |
| DuckDB | 72 | 80 |
| **Total** | **372 / 400** | **388 / 400** |

These exact-state counts include zero sign; they are not an ordinary numerical equality score. Two separate effects account for all observed changes:

* **Null / NaN representation:** across both version matrices, pandas default NumPy-backed reads turn 12 validity null row paths into NaN in memory. Writing those DataFrames back makes all 24 NaN row paths validity nulls, including the 12 originally present NaNs. Consequently each full matrix loses the original NaN state in exactly 12 end-to-end row paths. This is expected default pandas floating-point missing-value behavior; it is not a library defect. The Arrow-backed pandas path and the other three readers retain the null/NaN distinction in all observed cases. The original validity nulls remain nulls on the final disk representation even in the NumPy-backed path, but they became indistinguishable from NaNs in memory.
* **Signed zero:** some DuckDB 1.3.2 Parquet write paths change the positive zero state to negative zero when both signs are present in the fixture. The full older matrix contains 16 end-to-end positive-to-negative zero transitions (including repeated reader paths). The same fixtures and calls with DuckDB 2.0.1 exhibit no such transition; all 16 differences disappear. This is an observed version-specific representation difference; we do not infer an implementation root cause, rounding error for ordinary arithmetic, or general defect. All finite nonzero values and both infinities survive every stage in both matrices.

The code, per-row tagged evidence, schemas and per-stage transition counts are included. The independent `audit.py` reconstructs every transition and all summary counts from the saved evidence. Six tests cover distinct tags, actual Arrow validity, row alignment errors, full saved-evidence verification and corruption rejection, complete first-version replay, and a default pandas missingness control. Both pinned version matrices replayed byte-for-byte in two separate local invocations; both pass the independent verifier. No cross-platform reproduction is claimed.

## Reproduce

Use isolated Python 3.12 environments with the existing parent dependency versions, changing only DuckDB for the second environment. From this directory:

```sh
python -m pip install -r ../requirements.lock
export OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 POLARS_MAX_THREADS=1
python study.py --out /tmp/null-nan-results.json
python audit.py /tmp/null-nan-results.json
python -m unittest -v test_study.py
# In a separate environment with duckdb==2.0.1, all other pins unchanged:
python study.py --out /tmp/null-nan-results-duckdb2.json
python audit.py /tmp/null-nan-results-duckdb2.json
```

The independent verifier expects the fixed protocol SHA-256, identical row IDs and complete writer/reader fixture matrix. The first-version replay test compares to `results.json`, so execute the unit suite in the first environment. Output hashes: `results.json` 7e226d3655f722a1b1c9b109385418c9c6d3aaf157719211e4c35d0a805b2e63; `results-duckdb2.json` 02f80321d7e77ed216d943c26413436c4bd26ed8bf3920ce0c4faa980617877d. Prepared with automated development assistance; no peer review or production guarantee.
