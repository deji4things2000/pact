# Milestone 1E Parquet Validation Report

## Result

**Validation status: PASS for the 20 episodes and the executed controls listed here.**
This report is evidence for independent review, not a declaration of Milestone 1
approval. The supplied M1E material's exact expanded N01–N25 case definitions were
not preserved as a standalone workspace file; the executed negative suite comprises
the retained M1D N01–N25 matrix and M1E semantic controls. That unresolved traceability
gap is described below.

## Scope and reproducibility

The independent validator decoded stored Parquet files with PyArrow, checked the
authoritative schema registry, compared all decoded CSV values to Parquet, and ran
shared semantic checks on actual decoded rows.

| Evidence group | Episodes | Validation |
|---|---:|---|
| CLI generation, seeds 700–709 | 10 | Passed |
| Five scenario representatives, seeds 970–974 | 5 | Passed |
| Five robustness episodes, seeds 960–964 | 5 | Passed |
| **Total** | **20** | **Passed** |

Schema version: `milestone-1d/v2`. The absolute and relative numerical comparison
tolerances were both `1e-12`. The machine-readable report and per-episode reports are
in [`docs/review_logs/m1e-final-20261126T233005Z/`](docs/review_logs/m1e-final-20261126T233005Z/).

## CSV/Parquet comparisons

| Group | Top-level field comparisons | Scalar comparisons | Nested-array elements | Exact matches | Tolerance matches | Mismatches | Null-mask mismatches | Max absolute discrepancy |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| CLI episodes | 4,430 | 8,660 | 1,800 | 8,660 | 0 | 0 | 0 | 0 |
| Representative + robustness | 179,990 | 335,455 | 57,564 | 335,455 | 0 | 0 | 0 | 0 |
| **Total** | **184,420** | **344,115** | **59,364** | **344,115** | **0** | **0** | **0** | **0** |

Per-column records include expected logical type, observed Arrow type, CSV/Parquet
null counts, scalar and nested-element counts, discrepancy maxima, and first-mismatch
fields. Since all comparisons passed, first-mismatch fields are empty.

## Schema and footer evidence

For each validated episode/table pair, the evidence includes the observed Arrow schema
decoded from the stored Parquet file and actual Parquet footer metadata. Footer records
include row counts/groups, serialized size, column path, physical/logical type,
compression, compressed/uncompressed sizes, encodings, and available statistics.
Exact field order, types, and nullability were checked against
[`schemas/authoritative_dataset_schemas.json`](schemas/authoritative_dataset_schemas.json).
Per-file artifacts, sizes, and SHA-256 digests are indexed in
`parquet_artifact_inventory.csv`.

The independent decoder emitted both explicit `decoded_from_parquet` files and the
legacy decoded filenames. It did not use cached simulation frames.

## Semantic and feature isolation

All 20 reports passed the shared semantic validator. It checked the configured LiDAR
ray count/range, acquisition identity and timing, selected-value/timestamp identity,
freshness at the effective inclusive age limit, complete observation timelines, and
command interval/message-reference causality.

Each registered field has a unit, feature class, and rationale. Truth is offline
evaluation data; acquisition is audit-only; IDs and timestamps are metadata; detailed
receiver status fields are operational audit fields; and unapproved fields remain
prohibited. The report does not approve any prohibited feature for use.

## Negative and positive controls

There are 66 recorded validator executions: 33 cases against the production split
validator and standalone Parquet validator. This includes two valid positive controls
and 32 invalid-data cases (the previous M1D N01–N25 matrix plus S01/S01b/S02–S06).
All 66 executions had the expected acceptance/rejection and reason class. Each
negative row records expected and actual reasons, exception/result code, and
original/modified artifact hashes in
`parquet_negative_test_results.csv`.

The M1E instruction material also refers to an expanded N01–N25 matrix whose exact
case list is not available in the repository/session handoff. Accordingly this report
does **not** claim that the retained M1D N01–N25 cases substitute for that exact list.
Independent reviewer confirmation or the original matrix is needed to close this
traceability gap.

## Failure history and files

The first evidence preflight stopped before robustness generation because the
deliberately mismatched plant geometry violated the physical vehicle length invariant.
After correcting the geometry, a second gate stopped because the split manifest was
counted as an episode manifest. Both failed logs and their generated evidence were
retained. The final gate excluded `split_manifest.json` from episode discovery and
reused the already-generated episode seeds instead of rerunning them.

Full machine-readable validation:

- [`parquet_validation_report.json`](docs/review_logs/m1e-final-20261126T233005Z/parquet-validation/parquet_validation_report.json)
- [`parquet_validation_results.json`](docs/review_logs/m1e-final-20261126T233005Z/parquet-validation/parquet_validation_results.json)
- [`parquet_column_comparison.csv`](docs/review_logs/m1e-final-20261126T233005Z/parquet-validation/parquet_column_comparison.csv)
- [`parquet_temporal_validation.csv`](docs/review_logs/m1e-final-20261126T233005Z/parquet-validation/parquet_temporal_validation.csv)
- [`parquet_schema_validation.csv`](docs/review_logs/m1e-final-20261126T233005Z/parquet-validation/parquet_schema_validation.csv)
- [`parquet_feature_isolation.csv`](docs/review_logs/m1e-final-20261126T233005Z/parquet-validation/parquet_feature_isolation.csv)
- [`parquet_artifact_inventory.csv`](docs/review_logs/m1e-final-20261126T233005Z/parquet-validation/parquet_artifact_inventory.csv)
- [`parquet_negative_test_results.csv`](docs/review_logs/m1e-final-20261126T233005Z/parquet_negative_test_results.csv)

The companion archive is
[`MILESTONE_1E_PARQUET_VALIDATION_EVIDENCE.zip`](MILESTONE_1E_PARQUET_VALIDATION_EVIDENCE.zip).
