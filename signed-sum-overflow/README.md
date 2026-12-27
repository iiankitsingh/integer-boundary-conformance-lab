# Signed-int64 sums: valid inputs do not guarantee a representable total

A fixed-width integer column can preserve every input exactly and still be unable to represent its mathematical total. This extension of the existing conformance lab compares actual scalar and grouped summations on small invented signed-int64 quantity arrays. It is intentionally not an identifier-join, decimal invoice, timestamp, variance, performance or vulnerability study. All fixtures and four input orderings were specified before execution in [PROTOCOL.md](PROTOCOL.md).

## Results

The primary comparison excludes empty/all-null inputs from numeric accuracy counts, and excludes NumPy's planned null-inapplicable cases. Each row below pools the applicable numeric scalar and grouped cases for the named engine and pathway, including the fixed permutations. These are counts of deterministic checks, not independent experimental observations.

| Engine (pinned version) | Native exact | Native signed-int64 wrap | Explicit wide exact |
|---|---:|---:|---:|
| NumPy 2.2.6 | 24 | 16 | 40/40 |
| pandas 2.2.3 | 56 | 40 | 96/96 |
| Polars 1.31.0 | 56 | 40 | 96/96 |
| DuckDB 1.3.2 | 96 | 0 | 96/96 |
| PyArrow 19.0.1 | 56 | 40 | 96/96 |
| **Total** | **288** | **136** | **424/424** |

The full matrix comprises 976 rows: 848 applicable numeric checks (424 per pathway), 104 empty/all-null semantic observations and 24 pre-defined NumPy-null non-applicable rows. No API in the applicable matrix raised an exception or returned an unclassified discrepancy. All 248 applicable native totals whose mathematical sum fitted signed int64 were exact. Of the 176 applicable native totals outside that range, 136 returned the exact signed modular representative and 40 (all DuckDB) returned the mathematical total. Explicit wide pathways returned the mathematical total in every one of the 176 out-of-range cases and all 248 in-range cases. This includes the deliberately repeated permutations. All 244 method/engine/path/fixture order quartets returned the same observed category and value across the four orderings; this says nothing about internal intermediate accumulation or other inputs.

For example, `9223372036854775807 + 1` has a mathematical total of `9223372036854775808`. The native NumPy, pandas, Polars and PyArrow paths returned `-9223372036854775808` on the tested fixture, matching signed 64-bit modular arithmetic; the DuckDB native SUM returned `9223372036854775808` with SQL `typeof` reporting `HUGEINT`. NumPy's versioned documentation [explicitly describes modular integer sum arithmetic](https://numpy.org/doc/2.2/reference/generated/numpy.sum.html). We describe the other engines' observed results, not a new upstream defect or a claim about all versions, architectures or operations.

The tested explicit widening paths were NumPy `sum(dtype=object)`, pandas `object` Series (Python arbitrary integers), Polars `Int128`, DuckDB `CAST(... AS HUGEINT)` before `SUM`, and PyArrow `decimal128(38,0)` before summation. DuckDB's native BIGINT sum already uses a wider result on this version, so the explicit cast is only a control. Fixed-width wider types are still finite; this matrix does not establish unlimited arithmetic or equivalent behavior on every dataset. Python-object paths are not equivalent to fixed-width vectorized accumulation, and performance was not measured.

Null/empty conventions are separate from numerical overflow: the tested NumPy empty arrays and pandas/Polars empty/all-null reductions yielded zero where applicable; DuckDB and PyArrow yielded null. NumPy null-containing inputs were not coerced to float or counted as failures. The versioned [pandas sum API](https://pandas.pydata.org/pandas-docs/version/2.2/reference/api/pandas.Series.sum.html) and [PyArrow sum API](https://arrow.apache.org/docs/19.0/python/generated/pyarrow.compute.sum.html) expose minimum-count conventions. We did not alter those defaults or create synthetic empty groups in grouped APIs.

## Evidence and reproduction

Run with the **existing parent `requirements.lock`**, using a clean Python 3.12 environment and pinned engine versions:

```sh
# from the parent checkout
python3.12 -m venv .venv
. .venv/bin/activate
python -m pip install --only-binary=:all: -r requirements.lock
export OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 POLARS_MAX_THREADS=1
cd signed-sum-overflow
python -m unittest -v
python study.py --out fresh-results
python audit.py --out fresh-results
cmp results/fixtures.json fresh-results/fixtures.json
cmp results/results.csv fresh-results/results.csv
cmp results/summary.csv fresh-results/summary.csv
```

Cloud run: CPython 3.12.16, Linux x86_64; exact five library versions matched the parent lock. [Environment](results/environment.json) is recorded separately from numerical outputs and may differ on other systems. Eight tests passed. Independent [audit.py](audit.py) does not import the implementation: it reparses the protocol's independently transcribed decimal fixtures, uses exact 100-digit Decimal arithmetic and integer quotient/remainder for the mathematical/modular oracle, verifies all 976 classifications, every fixture/order and the 18 result-summary rows. Two full executions produced byte-identical data and environment files on the same machine. A cross-platform rerun is encouraged; no Mac result is claimed here.

- [Fixtures](results/fixtures.json) are entirely synthetic and use decimal strings for exact numbers.
- [All result rows](results/results.csv) retain expected mathematical integer, input cardinality, observed value, result type/kind, exception classification and whether mathematical total fits signed int64. Scalar Python return types alone do not reveal internal accumulator types (Polars additionally records the array input dtype). Blank fields represent inapplicable or null cases as tagged by the columns.
- [Summary](results/summary.csv) separates exact, wrap, rejection, unsupported and empty/all-null conventions across observed methods.
- [Protocol](PROTOCOL.md) and `PROTOCOL.sha256` record the fixed grid before outcomes. `SHA256SUMS` verifies the delivered snapshot.

This is a narrow reproducible numerical engineering artifact, prepared with automated development assistance. Existing repository code license applies; no new data rights or institutional affiliation are claimed. No production guidance, accounting conclusions, performance comparison or new defect claim is made.
