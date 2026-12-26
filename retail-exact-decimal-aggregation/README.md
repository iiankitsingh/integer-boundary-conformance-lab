# Exact decimal aggregation on real retail invoice lines

Prepared for Ankit Singh with automated development assistance. A new empirical extension of [Integer Boundary Conformance Lab](../README.md), moving from synthetic identifier-preservation cases to real, openly licensed decimal quantities. The question is whether tested data-engine aggregation and binary floating-point summation produce the same values as exact source-decimal arithmetic at a hypothetical penny-reporting boundary, and whether the point of rounding matters on this corpus.

## Source and frozen design

[UCI Online Retail](https://doi.org/10.24432/C5BW33), original public workbook with 541,909 lines from 2010–2011; 25,900 distinct exact invoice labels. We read quantity and unit-price numeric cell tokens from the workbook XML, using its invoice identifier only for grouping. No customer identifiers, invoice identifiers, line-level amounts or original workbook are redistributed. Negative quantities, negative prices and zeros are retained, not treated as missing. The public data describe item quantities and sterling unit prices; the arithmetic here is not verified revenue, payments, tax, financial obligations, accounting advice or an assessment of actual business processes.

The [protocol](PROTOCOL.md) was frozen before calculation. Exact input decimal strings are converted to integers at a lossless dynamically chosen scale, multiplied by exact integer quantities, and summed by invoice group. The raw price-token scale is 18; this is precision of the serialized source strings, not an assertion of the retailer's intended currency precision. The strict-cent subset is defined by mathematical equality to a multiple of .01 in those serialized values (490,735 lines across 25,404 groups). It is not a cleaned or filtered sales report.

For native integer engines, verify the sum of absolute line values fits signed int64 before aggregation. For native decimal aggregation, verify the raw preformed line values and their worst-case absolute sum fit Decimal128. Compare all grouped sums against Python arbitrary-precision integer and high-precision Decimal products/sums; these tests concern aggregation after forming exact products, not each engine's native multiplication or workbook import.

## Findings

| Exact engine operation | Groups compared | Exact integer/decimal oracle agrees |
|---|---:|---:|
| PyArrow Decimal128, full raw source scale | 25,900 | 25,900 |
| NumPy int64, strict-cent subset | 25,404 | 25,404 |
| pandas int64, strict-cent subset | 25,404 | 25,404 |
| SQLite integer SUM, strict-cent subset | 25,404 | 25,404 |
| PyArrow Decimal128 at scale 2, strict-cent subset | 25,404 | 25,404 |

All 127,516 native grouped results agreed under the tested input scales, types, bounds and library versions. Full-data Decimal accumulation independently reproduced all 25,900 raw integer-scaled group totals.

### Explicit binary floating-point conversion

Each actual integer quantity and raw decimal unit price was explicitly converted to binary64 or binary32 before multiplication. Group sums were evaluated in pre-specified orders and methods. The computed float value was converted back using its actual binary representation, then rounded to pennies with decimal half-even, so the comparison isolates the effect of representation and computation rather than formatting.

| Diagnostic | Maximum absolute numerical amount error (£) | Groups with a different rounded-penny report |
|---|---:|---:|
| Binary64 iterative source order | 6.37e−11 | 0 |
| Binary64 iterative reverse order | 3.10e−11 | 0 |
| Binary64 iterative ascending absolute magnitude | 2.73e−11 | 0 |
| Binary64 iterative descending absolute magnitude | 8.55e−11 | 0 |
| NumPy binary64 sum | 5.83e−12 | 0 |
| Python math.fsum on binary64 products | 5.83e−12 | 0 |
| NumPy binary32 sum | 0.00625 | 4 |
| NumPy binary32 reverse-order sum | 0.00625 | 4 |

**Observed numerical order differences need not change the reported penny.** The four binary64 iterative orders changed representable amount sums in 14,535 of 25,900 groups, but not a single rounded-penny result. Binary32 forward/reverse sums differed numerically in 7,845 groups without any order-dependent penny difference; each binary32 method nevertheless differed from the exact reference by one penny on four groups (four pence total absolute discrepancy, signed net zero). The lower-precision float is an intentional negative/stress control, not an identified upstream defect. All binary64 methods reproduced exact penny reports for this corpus, not a proof of universal suitability for monetary computations. math.fsum can mitigate addition error, not input/multiplication approximation.

### Point of rounding: an observed negative result

Using the exact source tokens, all three alternative reporting rules (round each line product half-even then sum; round unit price half-even before quantity multiplication; round invoice total half-away from zero) matched the reference invoice-level half-even report in **all 25,900 groups**, despite 51,174 line prices not being exact cent multiples in the serialized inputs. No exact half-cent line products or invoice totals occurred; no invoice total lay within 1e−9 pounds of a half-cent threshold. This is a finding specific to the observed workbook, not a general equivalence of rounding policies. No accounting rule is recommended or asserted legally correct.

## Validation and reproduction

The source readback was independently verified row-by-row with openpyxl: all 541,909 selected invoice labels, quantities and binary64 interpretations of source unit prices match the exact-token parser. The decimal-token oracle itself uses raw Office Open XML numeric strings; floating values from openpyxl are used only as a cross-check, not as exact input. A separate high-precision Decimal calculation checks all 25,900 group sums and 541,909 line-rounding outcomes; integer rounders are checked against Decimal half-even/half-away. Seven frozen unit tests cover scales, signed ties, width bounds, synthetic float rounding counterexample and real engine invocation. An additional offline fetcher extraction/hash test passes against the actual downloaded archive (no duplicate network retrieval). The source file hash and both frozen and derived artifact manifests pass. Two successive complete runs reproduce aggregate CSV/JSON byte-for-byte on the stated environment.

Environment: Linux x86_64, Python 3.12.16, NumPy 2.3.5, pandas 2.2.3, PyArrow 25.0.1, SQLite 3.55.0 (Python sqlite3), openpyxl 3.1.5, lxml 6.1.1. Source retrieval is a one-time public download; no API keys or third-party services are used for computation.

```sh
python -m pip install -r requirements.txt
python fetch.py data
(cd data && sha256sum -c SOURCES.sha256)
sha256sum -c FROZEN.sha256
export OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1
python -m unittest -v test_study test_fetch
python study.py 'data/Online Retail.xlsx' fresh-results
diff -r results fresh-results
sha256sum -c ARTIFACTS.sha256
```

Results: [aggregate summary](results/summary.json), [floating diagnostics](results/floating.csv). Reproducibility note: the first attempted computation was interrupted by cloud disconnection before result creation; the unchanged frozen analysis was restarted. No results were used to modify the method.

Source: Chen, D. (2015), *Online Retail* [Dataset], UCI ML Repository, [DOI 10.24432/C5BW33](https://doi.org/10.24432/C5BW33), [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). See [data attribution](data/ATTRIBUTION.md) for source URL and the introductory research citation. No new license is asserted for the original analysis code; no claim to source data ownership, institutional endorsement, or independent financial auditing.
