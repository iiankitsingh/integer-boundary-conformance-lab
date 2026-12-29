# Version and unsigned-integer replay

Follow-up to the frozen signed-int64 quantile study in [PR #2](https://github.com/iiankitsingh/integer-boundary-conformance-lab/pull/2). We preserved its signed fixtures and added four unsigned-int64 fixture bases: 10, 2^53−8, 2^63−8 (crossing the signed boundary), and 2^64−32. Both fixed multisets, rank conventions, six probabilities, nullable/non-null modes, and ascending-order controls were retained. Results are descriptive for the tested Linux x86-64 builds, not a general engine ranking or claim of newly discovered upstream defects.

## Results (29 Dec 2026)

| Dependency set | A | B |
| --- | --- | --- |
| NumPy | 2.5.5 | 2.3.5 |
| pandas | 3.1.2 | 2.2.3 |
| Polars | 1.31.0 | 1.31.0 |
| PyArrow | 27.0.0 | 25.0.1 |
| DuckDB | 2.0.1 | 2.0.1 |

Both sets produced **identical numeric observations and scalar representations**, including recorded warning categories, across all 3,540 matched calls (7,080 observations across both sets, not independent trials). Polars and DuckDB versions were unchanged between A and B. The signed per-method aggregate also matched the original Linux archive (NumPy 2.2.6, pandas 2.2.3, Polars 1.31.0, PyArrow 19.0.1, DuckDB 1.3.2); this was an aggregate comparison, not a row-by-row comparison to the old archive. The previous macOS arm64 discrepancy is not resolved or re-tested by this Linux experiment.

| Input | Calls per set | Exact | Rounded binary64 float | Integer equal to rounded binary64, but not exact | Other | Direct rank controls exact |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Signed | 1,950 | 1,515 | 412 | 23 | 0 | 300/300 |
| Unsigned | 1,590 | 1,210 | 362 | 18 | 0 | 240/240 |

For unsigned inputs, discrete lower/higher quantiles returned the exact selected original integer in all tested NumPy, pandas and Arrow cases; DuckDB's different discrete rank convention also passed all its own 96 cases. Polars lower/higher returned float in this tested version, with 82/192 exact and 110/192 rounded to nearest binary64. Direct sorted integer selection preserved all 240 original observations. At q=1 on the maximal uint64 fixture, the exact endpoint is 18446744073709551615; the nearest binary64 value is 18446744073709551616, outside the unsigned 64-bit domain. That is a representational rounding result, not an additional arithmetic error. pandas nullable linear results produced 18 integers equal to nearest binary64 but not equal to the exact reference; 12 upper-bound warnings appeared per set. All 150 order-repeat controls per input type and dependency set agreed.

## Reproduce

Use Python 3.12.16 on Linux x86-64 and a fresh environment. In this directory, install the five exact versions for one set:

```sh
# Set A
python -m pip install numpy==2.5.5 pandas==3.1.2 polars==1.31.0 pyarrow==27.0.0 duckdb==2.0.1
export OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 POLARS_MAX_THREADS=1
python version_replay.py --out fresh-A
# In a separate fresh environment, use set B:
# numpy==2.3.5 pandas==2.2.3 polars==1.31.0 pyarrow==25.0.1 duckdb==2.0.1
# python version_replay.py --out fresh-B
# cmp fresh-A/signed.csv fresh-B/signed.csv
# cmp fresh-A/unsigned.csv fresh-B/unsigned.csv
```

The checked-in [runner](version_replay.py) uses the existing study module and the independently written frequency-rank and exact ties-to-even oracle in [audit.py](audit.py), reconstructing every expected key and verifying actual rational errors, scalar representation, classification, and direct and order controls. Two independent runs of the unchanged signed study and its unsigned adaptation under set A produced byte-identical archives. The final standalone runner reproduced both sets' CSV observations exactly. Five extra engine-typed uint64 maximum controls and four deliberate evidence-corruption checks passed. The full project test suite was not rerun in this extension. Fresh output destinations must not exist. No external data or new license was introduced.

Recorded CSV SHA-256 (identical between A and B):

- signed.csv: `711576f9568d5c87dd7414cd76d8a5c1bb564edf014c5962ec7ef950fe02b0a2`
- unsigned.csv: `c286029c9566d12fd16a7b09ce98652818e5efcbd12904998ddbae7917799fb8`

All input values are synthetic; the comparison is version-specific and covers only these fixed quantile fixtures. Automated development assistance was used; this follow-up is not peer reviewed. The existing PR remains draft until reviewed.
