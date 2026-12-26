# Regression metric numerical stability: representation versus computation

A reproducible extension of the Integer Boundary Conformance Lab, inspired by an independent verification of [Hugging Face Evaluate #940](https://github.com/huggingface/evaluate/pull/940#issuecomment-8088309567). This is a synthetic numerical experiment, not a claim that the linked pull request is defective. Its schema change fixes important precision loss; the study isolates a separate formula-level effect.

## Results

90 fixed-seed synthetic integer regression fixtures, 10 additive offsets, two floating-point input representations, three implementations: **1,800 input cases, 5,400 metric evaluations**. Identical fixtures are paired across offsets. The integer and represented-input rational oracles were independently audited.

| Input format and offset | Input vectors changed on cast | Native NumPy / sklearn errors > 1e−8¹ | Maximum error | Centered comparator maximum error |
|---|---:|---:|---:|---:|
| float32, 0 | 0/90 | 65/90 | 2.57e−7 | 2.22e−16 |
| float32, 2²³ | 0/90 | 86/90 | 0.1571 | 2.22e−16 |
| float32, 2²⁴ | 86/90 | 84/89 | 2.625 | 8.88e−16 |
| float64, 2⁴⁰ | 0/90 | 0/90 | 5.03e−9 | 2.22e−16 |
| float64, 2⁵² | 0/90 | 81/90 | 0.1571 | 2.22e−16 |
| float64, 2⁵³ | 86/90 | 82/89 | 2.625 | 8.88e−16 |

¹ Error relative to the exact **represented-input** rational oracle, only where represented references remain nonconstant. A constant represented vector is undefined, not counted as a numerical error. The two tested native implementations returned identical summarized error patterns; this does not establish equivalence elsewhere. At extreme float32 offsets (2⁴⁰ and higher), all 90 references collapsed to constants, so no valid implementation-error comparison is possible.

![Source-derived chart of observed precision errors, input quantization, and constant references](results/precision.svg)

The critical distinction: even when **all inputs remain exactly representable**, finite-precision averaging at a large offset can introduce a metric error. At 2⁵² in float64, the actual scikit-learn scorer and straightforward NumPy formula exceeded the 1e−8 error threshold on 81 of 90 cases. The centered comparator subtracts the first represented reference before computing a stable mean and sum of squares; all nonconstant represented-input cases were within 1e−8 of exact arithmetic. This is not novel methodology or a general implementation recommendation. Beyond the format's exact integer range, the loss can happen before scoring, and stable arithmetic cannot recover erased information: the largest represented-vs-intended score gap in the float64 2⁵³ group is 5.517857.

## Reproduce

Python 3.12.16, NumPy 2.3.5, scikit-learn 1.8.0, SciPy 1.17.0.

```sh
python -m pip install -r requirements.txt
sha256sum -c FROZEN.sha256
python -m unittest -q
OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 python experiment.py
python audit.py
python plot.py
sha256sum -c ARTIFACTS.sha256
```

Six tests passed. A full second execution reproduced the three raw outputs byte-for-byte; independent audit checked all 5,400 raw rows and all 240 summaries against direct Fraction arithmetic and rederived counts. Protocol, experiment and tests were hashed before running the experiment. The SVG is generated from the actual summary, not a decorative or simulated image.

**Limitations:** bounded integer synthetic fixtures only; no real-valued, weighted, multivariate or extremely overflowing workloads, no performance/timing estimates, no independent full Evaluate loader reproduction in this extension. The prior public review is a separate test of its actual public loader. No claims of general library defects, statistical novelty, peer review, affiliation or real-world efficacy. The sample is fixed, descriptive, and not a random draw from a natural data distribution. Code and results are original to this extension; no external source or dataset is redistributed and no separate license grant is made here.
