# DuckDB 2.0.1 resolves the historical nanosecond-loss result in this fixture

Version-only addendum to the [timezone-aware timestamp interchange audit](../README.md). The original experiment deliberately pinned DuckDB 1.3.2 to match the parent integer-boundary lab. This check repeats the exact same 268-row fixture, 80 writer-reader paths and dependency versions, updating **only DuckDB to 2.0.1**, confirmed current stable release as of 26 Dec 2026 UTC ([official release announcement](https://duckdb.org/2026/11/20/announcing-duckdb-201), [PyPI release](https://pypi.org/project/duckdb/2.0.1/)). Development versions were excluded.

| Measure | DuckDB 1.3.2 | DuckDB 2.0.1 |
|---|---:|---:|
| Exact reader cells, all engines | 3,406/4,288 | **4,288/4,288** |
| Exact reader cells involving DuckDB | 994/1,876 | **1,876/1,876** |
| Maximum absolute instant difference | 999 ns | **0 ns** |
| Distinct non-null Arrow→DuckDB instants (within-zone count) | 153/263 | **263/263** |
| Original timezone label retained, matrix paths | 52/80 | 52/80 |
| DuckDB SQL logical type on Arrow/Parquet input | TIMESTAMP WITH TIME ZONE | TIMESTAMPTZ_NS |
| DuckDB Parquet/output Arrow timestamp unit | us | ns |

The older precision loss **does not occur** in the tested 2.0.1 routes; all 882 previously quantized values now preserve the exact UTC instant. The new native timestamp type agrees with [current DuckDB documentation](https://duckdb.org/docs/lts/sql/data_types/timestamp). The historical behavior remains relevant to older deployments but should not be described as a present DuckDB limitation.

Timezone label preservation remains a separate property: DuckDB still represents an instant in the selected session timezone, UTC in the cross-engine matrix. Original non-UTC IANA labels were not preserved as per-value metadata through these routes. Direct native SQL testing across 18 zone/source/session combinations per version verifies the type change on Arrow and Parquet import, that 2.0.1 epoch_ns returns all original integers exactly, and that session-zone rendering of the selected exact-second control is consistent across versions. No production bug report is warranted, and this test says nothing about different timestamp types, other DuckDB releases or external libraries and services.

## Reproduce

The parent fixture and timezone SHA files reproduced byte-identically. Run from this addendum directory. The older environment uses the parent requirements.lock; the current environment uses this addendum's requirements.lock. Python 3.12.16 Linux x86-64; same pandas 2.2.3, Polars 1.31.0, PyArrow 19.0.1, NumPy 2.2.6 and tzdata 2026.6 (IANA 2026f).

```sh
sha256sum -c FROZEN.sha256
python3.12 -m venv .venv-old
.venv-old/bin/pip install --only-binary=:all: -r ../requirements.lock
python3.12 -m venv .venv-new
.venv-new/bin/pip install --only-binary=:all: -r requirements.lock
.venv-old/bin/python ../study.py --out older-results
.venv-old/bin/python ../audit.py --out older-results
.venv-new/bin/python -m unittest -v
.venv-new/bin/python study.py --out fresh-results
.venv-new/bin/python audit.py --out fresh-results
.venv-old/bin/python native.py older-results/fixtures.csv fresh-results/native-old.csv
.venv-new/bin/python native.py fresh-results/fixtures.csv fresh-results/native-new.csv
.venv-new/bin/python compare.py older-results fresh-results
diff -r results fresh-results
sha256sum -c ARTIFACTS.sha256
```

The original 1.3.2 Python API method fetch_arrow_table no longer exists in 2.0.1; replace it with to_arrow_table only in the copied study and audit. The current API emits a warning about an extra copy on DB-API Arrow output; this is a functional audit, not a performance comparison. The independent audit's historical fixed 263→153 count assertion was replaced by a report of the actual distinct count. Other fixture generation, oracle and analysis methods remain the parent implementation.

Six tests passed, independent source and native-API extraction checks reproduced 1,072 writer cells and every 4,288 reader cell, and all 18 direct native type/session combinations per release were confirmed. Two full Linux runs and an independent Apple M1 replay produced byte-identical output (including 16 writer-reader comparison rows and 36 native records). Original data are synthetic timestamp fixtures with IANA provenance preserved, no external user data or services. Prepared with automated development assistance; this is a version-bounded engineering check, not an upstream defect, academic novel result or endorsement.
