# Timestamp interchange: UTC instant, precision and timezone labels are separate contracts

Companion to the [integer-boundary conformance lab](../README.md). This audit checks what happens when nanosecond-resolution timezone-aware timestamps travel through actual Parquet writer-reader pairs. It separates instant fidelity, unit fidelity and timezone-label fidelity: a pipeline may preserve a timestamp's approximate instant while discarding nanoseconds or normalizing the display timezone by design.

## Current-version follow-up

[DuckDB 2.0.1 version comparison](duckdb-version-comparison/README.md) repeats the same fixture and matrix with only DuckDB updated. All 4,288/4,288 reader values now preserve exact UTC instants; all 882 historical quantizations disappear. Timezone-label retention remains 52/80 paths. The precision loss below describes 1.3.2 only, not the tested current 2.0.1 release. Both comparison environments reproduced exactly on Mac.

## Historical results (DuckDB 1.3.2)

Five IANA reference zones (America/New_York, Europe/London, Australia/Lord_Howe, Asia/Kathmandu, UTC), 268 fixture rows including five nulls; all six known 2024 DST transition instants were independently detected in pinned tzdata. Source rows include negative epochs, nanosecond residues, spring-forward gaps and repeated fall-back hours, including a half-hour DST shift. All are constructed calendar fixtures; no personal or production timestamps.

| Writer → Reader family | Pair combinations over five zones | Exact UTC row checks | Named timezone retained |
|---|---:|---:|---:|
| Arrow/pandas/Polars → Arrow/pandas/Polars | 45 | 2,412/2,412 | 45/45 |
| DuckDB participates as writer, reader or both | 35 | 994/1,876 | 7/35 (UTC source only) |
| Total | 80 | 3,406/4,288 | 52/80 |

Counts include nulls, which were preserved in every pair. The nine pairs excluding DuckDB preserved all 263 non-null instants and five nulls across the five zones. Each of the seven pairs involving DuckDB 1.3.2 preserves 137/263 real instants exactly; the other 126 quantize to integer microseconds, with a maximum absolute delta 999 ns and no unexpected conversion. Among those 126 per pair, 81 are consistent with both flooring and truncation; 45 negative-epoch rows specifically match truncation toward zero. The distinction matters around the Unix epoch. Arrow/pandas/Polars preserve the original IANA name; DuckDB's UTC session and its timezone-aware microsecond representation normalize labels to UTC.

A separate descriptive count from the retained reader cells illustrates identity risk: in the Arrow→DuckDB case, 263 distinct non-null instants become 153 distinct microsecond-valued instants across the five zones (distinctness counted separately within each zone). Hence precision loss can conflate otherwise distinct event IDs. This finding is confined to the deliberately chosen near-boundary fixture and pinned versions.

**Positive controls:** storing integer UTC nanoseconds as int64 rather than a datetime type preserves all 1,072 values (20 zone-reader paths); DuckDB's timezone-free TIMESTAMP_NS control preserves all 268 values, but does not retain timezone information and must not be treated as an interchangeable aware datetime. All 2,626 checked offsets matched the pinned reference where the original zone (or normalized UTC alias) remained available. Real fall-back fold instants stay distinguishable at their hour or half-hour separation in this fixture; sub-microsecond instants are a different issue.

## Protocol and methods

[PROTOCOL.md](PROTOCOL.md) was fixed before collecting outcomes. Initial Parquet stores use explicitly constructed Arrow timestamp[ns, IANA zone], with a stable integer row ID. The pandas writer intentionally uses PyArrow as its Parquet backend; this is not a claim of a fourth independent Parquet implementation. Polars and DuckDB use their native writers. For each file, compare the physical stored ticks converted using its actual unit and the independent UTC integer reference. Each of four engines reads every file. Numeric verification never converts a timestamp through binary floating point or an ordinary microsecond-only Python datetime. UTC calendar anchors are independently rebuilt with calendar.timegm; timezone rendering at microsecond resolution checks offsets, not nanosecond identity or an implementation-specific fold attribute.

Pinned runtime in [requirements.lock](requirements.lock): Python 3.12.16, pandas 2.2.3, PyArrow 19.0.1, Polars 1.31.0, DuckDB 1.3.2, NumPy 2.2.6, Python tzdata 2026.6 (IANA 2026f). The reference timezone search path is explicitly emptied to use the tzdata package; exact source zone-file SHA256s are in [timezone_hashes.csv](results/timezone_hashes.csv). Engines can carry different internal timezone databases; this does not claim they all use the Python reference version.

### Expected representation differences, not an upstream defect

DuckDB's [timestamp type documentation for 1.5](https://duckdb.org/docs/1.5/sql/data_types/timestamp) documents the historical loss of precision when converting timezone-aware nanosecond Parquet columns to a timezone-aware microsecond type. Its [current timestamp documentation](https://duckdb.org/docs/lts/sql/data_types/timestamp) now describes a nanosecond-aware datatype in newer versions; this study deliberately tests version 1.3.2, matching the existing integer lab, and does not generalize to newer DuckDB releases. Timestamp wall-clock formatting uses the session timezone. Python's [zoneinfo documentation](https://docs.python.org/3/library/zoneinfo.html) describes tzdata fallback and ambiguous-time fold handling. [IANA timezone database](https://www.iana.org/time-zones) provides rule data. These are documented datatype/representation observations, not a newly discovered library defect. If submicrosecond identity or original zone-name provenance matters, explicitly test the actual writer-reader versions and consider storing integer UTC ns and separate IANA zone names with a documented interpretation contract.

## Reproduction

No external source records or APIs. Dependency installation requires the Python package index; the study runs locally afterward. From this directory:

```sh
python3.12 -m venv .venv
. .venv/bin/activate
python -m pip install --only-binary=:all: -r requirements.lock
sha256sum -c FROZEN.sha256
python -m unittest -v
python study.py --out fresh-results
python audit.py --out fresh-results
diff -r results fresh-results
sha256sum -c ARTIFACTS.sha256
```

Six regression tests passed (including the independently constructed Lord Howe half-hour ambiguous-time pair via all four readers). Independent audit reproduced 268 fixture values, 18 reference fold=1 rows, 1,072 file writer cells, 4,288 reader cells through separately executed native extraction APIs (Arrow scalar .value, pandas Timestamp .value, Polars .dt.epoch('ns') and DuckDB epoch_ns SQL), 80 matrix rows and 25 control paths. Two complete Linux runs and an independent Apple M1 replay reproduced all eight output files byte-for-byte; all six Mac tests passed. Exact integer UTC ns values appear as decimal strings in CSV; downstream software should parse exact integers, not binary64.

This small deterministic engineering conformance artifact covers the specified versions, fixtures, types and Parquet APIs. It is not a performance benchmark, integration system design, or guarantee of correct timezone rules for all years, zones, engines and versions. Prepared with automated development assistance; no new code license assigned, underlying IANA tzdata retains its original terms.
