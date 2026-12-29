# Integer quantiles and order-statistic precision

A synthetic conformance extension of the parent project, comparing explicit signed-int64 inputs in NumPy 2.2.6, pandas 2.2.3, Polars 1.31.0, PyArrow 19.0.1, DuckDB 1.3.2. The question: when the intended output is an order statistic, does the result itself retain the selected original integer? For interpolated quantiles, how does the reported numeric value compare with the exact rational result and its nearest binary64 representation?

## Linux findings (descending input, fixed cases)

| Engine | Discrete quantiles exact / tested | Linear/continuous exact / tested | Direct sorted integer selection |
|---|---:|---:|---:|
| NumPy | 120/120 (lower/higher) | 25/60 | 60/60 |
| pandas | 240/240 (lower/higher) | 50/120 | 60/60 |
| Polars | 120/240 (lower/higher) | 50/120 | 60/60 |
| PyArrow | 240/240 (lower/higher) | 50/120 | 60/60 |
| DuckDB | 120/120 (disc) | 50/120 | 60/60 |

The Polars Series API in this pinned version returned floats for every tested lower/higher case, including exact rank values outside binary64's exact integer range. For instance, the highest rank of a fixture ending in signed-int64 max returned numeric 2^63 rather than 2^63−1. This equals the nearest binary64 representation, not an additional arithmetic discrepancy. Direct sorting plus index selection preserved the original integer in all 300 cases, across all five libraries. DuckDB's discrete quantile uses a different rank convention than lower/higher; we compare each to its own oracle rather than directly equating the methods.

Across all **1,950 Linux calls**, 1,515 matched the exact reference, 412 returned the nearest binary64 value as a float, and 23 returned an **integer** numerically equal to the nearest binary64 value but not equal to the exact rational reference. All 23 latter cases appeared in pandas nullable Int64 linear interpolation, including a maximum rank on the negative-int64 fixture that returned −2^63 rather than −2^63+31. Twelve corresponding upper-bound nullable linear calls emitted RuntimeWarning. No result was farther from the mathematical reference than the nearest binary64 value; no exceptions were observed. Returning an integer is therefore not sufficient evidence of preservation. The ascending-order control repeated 150 comparisons and all matched the corresponding descending observations.

## Independent Mac arm64 replay

The same unchanged study was run twice on macOS 27.2.1 arm64, Python 3.12.15, with the same five package versions; the two Mac result sets were byte-identical. Of 1,950 calls, 1,938 rows match the Linux archive exactly. Twelve rows differ, all for pandas nullable Int64 linear quantiles near signed-int64 maximum. Linux returned the float 2^63 in these cases, with one RuntimeWarning each; Mac returned the integer 2^63−1 with two RuntimeWarnings each. Two endpoint results are exact on Mac and ten are neither exact nor equal to the nearest binary64 reference. These integer results are not necessarily less accurate than Linux's float; the representational outcome differs. Overall Mac counts: 1,517 exact, 400 rounded binary64 floats, 23 integers equal to rounded binary64, 10 other finite results. All 300 direct selections remained exact. Platform, Python and binary builds differ, so the experiment does not isolate a causal factor. The independent audit deliberately checks both archived platform-specific outcomes rather than discarding discrepancies.

This is a fixed-fixture, version-specific result, not a general library ranking or new upstream-defect assertion. Do not use interpolated quantiles to infer exact identifiers or money amounts without considering the output representation and the actual statistical estimand. If the intended statistic is a discrete selected observation, an integer-preserving sorted rank operation is a useful independent control.

## Method and reproducibility

The [protocol](PROTOCOL.md) was frozen before computation. Five bases, two multisets, six binary-exact quantile probabilities, non-null and supported nullable input, method-specific exact rational oracles; no external datasets. The descriptive classification was expanded after the initial run to distinguish the 23 nonexact integer results that equal nearest binary64 from a genuinely different numeric value. Warning categories were recorded on the replay. The classification change does not alter inputs, selected statistics, numerical results or prespecified rank rules.

With the parent pinned environment, from this directory:

```sh
export OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 POLARS_MAX_THREADS=1
python study.py --out fresh-results
python -S audit.py --results fresh-results
python -m unittest -v
diff -r results fresh-results
```

Two Linux Python 3.12.16 replays reproduced all three archived files byte-for-byte. The independent stdlib-only audit reconstructs the full 1,950-key grid from independently transcribed frequency tables, exact selected ranks, exact ties-to-even binary64 rounding and all 19 summary groups, including 300 integer controls, 150 order-repeat controls and 12 warning cases. Eight tests passed, including deliberate report corruption, synthetic rank/representation controls and two cross-platform archive checks. The saved JSON records exact integers and fractions as strings, avoiding accidental precision loss in consumer tools. For Mac arm64 replay use a separate output directory and `python -S audit.py --platform macos-arm64 --results fresh-results`, then compare against `results-macos-arm64`. No newer-version claim is made.

Official API references: [NumPy quantile](https://numpy.org/doc/2.2/reference/generated/numpy.quantile.html), [pandas Series.quantile](https://pandas.pydata.org/pandas-docs/version/2.2/reference/api/pandas.Series.quantile.html), [Polars Series.quantile](https://docs.pola.rs/api/python/dev/reference/series/api/polars.Series.quantile.html), [Arrow quantile](https://arrow.apache.org/docs/19.0/python/generated/pyarrow.compute.quantile.html), [DuckDB aggregate quantiles](https://duckdb.org/docs/stable/sql/functions/aggregates.html). The analysis uses the pinned versions, not necessarily the currently documented versions. Prepared with automated development assistance; not peer reviewed. Existing repository terms are unchanged.
