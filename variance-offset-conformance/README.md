# Variance translation and order conformance for represented binary64 inputs
Prepared for Ankit Singh with automated development assistance. Extension of integer-boundary-conformance-lab, investigating a distinct practical numerical property rather than identifier or timestamp representation: variance should be mathematically invariant under adding an exactly represented constant. Different finite-precision accumulation and chunking policies need not attain exact invariance.

## Design
8,640 checks: 5 offsets (0, 2^30, 2^45, 2^50, 2^52), four sample sizes (5,31,257,4097), three predetermined small-integer patterns, two missingness patterns, three orders, population/sample variance, raw and centered input, six actual pinned engine paths. All intended input integers are exactly represented in binary64, independently checked before execution; no loss at input conversion. The exact mathematical variance is a rational computed over the nonnull represented integers, so the effect of accumulation is separated from input precision. Raw positive offsets are deliberately extreme stress fixtures, not representative production values. Known-offset centering is a mathematically equivalent control; the subtraction is checked to reproduce the exact small integer deltas. No algorithm or library superiority claim.

| Engine path | Raw checks above 1e-8 relative error (of 720) | Maximum raw relative error | Centered checks above threshold (of 720) |
|---|---:|---:|---:|
| NumPy 2.2.6 nanvar | 266 | 0.250356 | 0 |
| pandas 2.2.3 var | 266 | 0.250356 | 0 |
| Arrow 19.0.1 variance, one array | 254 | 0.251136 | 0 |
| Arrow 19.0.1 variance, three chunks | 436 | 0.408583 | 0 |
| Polars 1.31.0 var | 350 | 2.550404 | 0 |
| DuckDB 2.0.1 var_pop/var_samp | 492 | 11.959410 | 0 |

All 8,640 results finite. Overall 2,064/4,320 raw stress cases exceed the predeclared threshold; 0/4,320 known-offset-centered controls exceed it. Largest centered relative error over entire matrix is 5.8783e-15. These are deterministic synthetic stress-case counts, not estimates of failure frequency, financial risk or upstream defect rates.

The pinned extreme DuckDB result (offset 2^50, n=4097 sparse pattern, null-masked and descending, sample variance) has exact rational 317070271/12330632 = 25.714032419425056 and output 333.2386784391911. The exact centered control uses the same represented deltas with no mathematical change in variance. This example is not representative of all queries, other versions or libraries, and does not establish a new upstream defect. The maximum NumPy/pandas raw example at offset 2^52 gives value 5.0 versus exact 12330631/3083536, approximately 3.99886.

### Order and chunk boundaries
Inputs with identical multisets can produce different floating-point outputs under changed order or chunk boundaries. Among the raw controls, 536/720 Arrow contiguous versus three-chunk comparisons have different binary64 outputs; 220/720 after exact centering still differ, though all centered relative errors are below threshold. Exact binary identity is therefore a much stricter criterion than numeric agreement: order/chunk summary counts any differing binary64 result, even in the final fraction of an ULP. This illustrates why high-quality numerical reproducibility should preserve schema, represented input, comparison tolerance, and relevant accumulator/chunk semantics.

No statement that centering is universally safe for every dataset or transformation: here a known exact integral offset is representable and subtraction demonstrably preserves every delta. Actual datasets may already have quantized input before any centering; that loss cannot be recovered. No performance, financial, engineering, or production guidance or universal algorithm ranking.

## Reproduce and verify
Python 3.12.16, CPU Linux, pinned requirements. DuckDB single thread; no parallel execution assumptions.
```
python -m unittest -v
python study.py
python summarize.py
python audit.py
sha256sum -c replay.sha256
```
Six unit tests pass. Independent standard-library Fraction central-deviation oracle verifies all 8,640 rows, exact variance values and relative error classification; checks 60 aggregate summaries, 2,880 order groups, and 1,440 Arrow chunk comparisons. Two complete reference Linux runs yielded byte-identical outputs. Independent Apple M1 verification passed all six tests and the 8,640-row rational audit. The Mac had 2,066 raw threshold exceedances rather than 2,064 (10 individual classifications changed; Polars net +2), no centered exceedances, and the same largest DuckDB example. Exact input oracle and primary conclusion agree; some raw numerical and chunk/order values differ by platform. MAC-summary.csv and MAC-order-chunk-summary.csv retain the separately validated aggregate Mac results. Full exact results include input fixture identifiers, exact rational, decimal and hexadecimal output, status, absolute/relative error and correctly-rounded-float equality.
Frozen protocol SHA256 16cefbfa435a297e6d00603ff424b992a804e9df82e26d18f67e2deba40f24e9. Only original generated integer deltas; no external or private dataset, new license grant or upstream report claim. This is bounded conformance evidence for reproducible numerical research, not a novel result.
