# Parquet Dataset Integrity Validation Report

**Status:** PASS for the files and episodes listed in this report.  
**Schema version:** `milestone-1d/v2`  
**Validator:** [`scripts/validate_parquet_integrity.py`](./scripts/validate_parquet_integrity.py), decoding stored Parquet with PyArrow.  
**Evidence archive:** [`PARQUET_VALIDATION_EVIDENCE.zip`](./PARQUET_VALIDATION_EVIDENCE.zip)

## Scope and method

The validator used the static registry at
[`schemas/authoritative_dataset_schemas.json`](./schemas/authoritative_dataset_schemas.json),
not inferred schemas from the sampled files. For every episode it independently:

1. Required the exact eight truth/observation/acquisition/operational CSV and Parquet
   artifact roles, unique paths, and an exact manifest path list.
2. Recomputed SHA-256 for each artifact and compared it with the episode manifest.
3. Decoded Parquet via PyArrow and required exact registered field order, types, and
   nullability; checked declared manifest schemas against the same registry.
4. Parsed the CSV values using registered types and compared them to decoded Parquet
   rows. Float values use absolute and relative tolerances of `1e-12`; empty CSV cells
   represent null, while NaN/Infinity are rejected. Nested acquisition structs are
   canonical JSON in CSV.
5. Checked episode and scenario-group identifiers, contiguous unique truth ticks,
   expected truth row counts, unique observation decision ticks, configured sensor
   latency, acquisition/dropout flag consistency, measurement/arrival/decision/age
   causality, command tick coverage, and command references to known messages that
   arrived no later than command issue time.
6. Wrote decoded CSV and JSONL, metadata, schema, hashes, and JSON/Markdown reports.

The validator does not establish that the simulated sensor or vehicle models
correspond to physical hardware. Integrity results apply only to the files listed
below.

## Final release-gate batch

The final release gate at
[`docs/review_logs/m1d-final-20261126T220053Z/`](./docs/review_logs/m1d-final-20261126T220053Z/)
generated and independently validated 10 episodes, seeds 700–709. All ten had valid
hashes, schemas, and CSV/Parquet semantics:

| Seed | Episode ID | Truth rows | Observation rows | Acquisition rows | Operational rows | Result |
|---:|---|---:|---:|---:|---:|---|
| 700 | `5fc080f5694c-44bca4730847-s00000700` | 3 | 3 | 15 | 2 | PASS |
| 701 | `2743cc4bb12c-a0631e55d1a0-s00000701` | 3 | 3 | 15 | 2 | PASS |
| 702 | `81f73868d0d7-213d5883b1c5-s00000702` | 3 | 3 | 15 | 2 | PASS |
| 703 | `ae15f66cef5b-f2394ba9da8e-s00000703` | 3 | 3 | 15 | 2 | PASS |
| 704 | `183a74d21dab-2c26a412047e-s00000704` | 3 | 3 | 15 | 2 | PASS |
| 705 | `749d73ab5f2d-b988935c167e-s00000705` | 3 | 3 | 15 | 2 | PASS |
| 706 | `6da62be26934-6afa40d6a411-s00000706` | 3 | 3 | 15 | 2 | PASS |
| 707 | `74ccf80a4532-944a13bdea8e-s00000707` | 3 | 3 | 15 | 2 | PASS |
| 708 | `dcb818d8b998-c2587f03aa33-s00000708` | 3 | 3 | 15 | 2 | PASS |
| 709 | `b0f1d10ae03a-5b9be6a1345b-s00000709` | 3 | 3 | 15 | 2 | PASS |

These gate episodes used a deliberately short `0.1 s` horizon for CLI and artifact
integration; they are integrity fixtures, not navigation-success claims. The machine
report with hashes for every artifact is
[`parquet_validation_report.json`](./docs/review_logs/m1d-final-20261126T220053Z/parquet-validation/parquet_validation_report.json);
the executed validator command and result are captured in
[`parquet-integrity.log`](./docs/review_logs/m1d-final-20261126T220053Z/parquet-integrity.log).

## Representative seed-42 episode

The separate operational seed-42 episode contains 188 truth rows, 188 observation
rows, 940 acquisition audit rows, and 187 operational command rows. It reached its
goal, but navigation outcome is not part of this artifact-integrity pass/fail
criterion. Its independent validator report is at
[`parquet-validation/PARQUET_VALIDATION_REPORT.md`](./docs/review_artifacts/m1d-final-release-verified/parquet-validation/PARQUET_VALIDATION_REPORT.md);
the episode manifest includes each output artifact's SHA-256.

## Negative and regression controls

The full test run includes 25 invalid-input controls in
[`tests/integration/test_m1d_negative_matrix.py`](./tests/integration/test_m1d_negative_matrix.py).
Each mutation is checked by the production split validator and the standalone
validator; hash-correct file mutations recompute the affected digest. Controls cover
missing artifacts/hashes, malformed or incorrect hashes, missing/duplicate roles,
path-list mismatch, invalid schemas, CSV header/column defects, Parquet type changes,
duplicate or malformed ticks/IDs, scenario-group mismatch, timing/age causality,
duplicate acquisition keys, dropout inconsistency, latency mismatch, and commands
referencing future-arriving messages.

The release log reports all negative tests passed as part of the 126-test run:
[`pytest-coverage.log`](./docs/review_logs/m1d-final-20261126T220053Z/pytest-coverage.log)
and
[`manifest-negative-tests.log`](./docs/review_logs/m1d-final-20261126T220053Z/manifest-negative-tests.log).
The standalone validator's positive decode and wrong-type/CSV-mismatch controls are
also in
[`test_m1d_parquet_validation.py`](./tests/integration/test_m1d_parquet_validation.py).

## Reproduction

From the repository root, with project dependencies installed:

```bash
python scripts/export_dataset_schema.py
python scripts/validate_parquet_integrity.py \
  --manifest docs/review_logs/m1d-final-20261126T220053Z/cli-output/episode_straight_700_manifest.json \
  --manifest docs/review_logs/m1d-final-20261126T220053Z/cli-output/episode_straight_701_manifest.json \
  --manifest docs/review_logs/m1d-final-20261126T220053Z/cli-output/episode_straight_702_manifest.json \
  --manifest docs/review_logs/m1d-final-20261126T220053Z/cli-output/episode_straight_703_manifest.json \
  --manifest docs/review_logs/m1d-final-20261126T220053Z/cli-output/episode_straight_704_manifest.json \
  --manifest docs/review_logs/m1d-final-20261126T220053Z/cli-output/episode_straight_705_manifest.json \
  --manifest docs/review_logs/m1d-final-20261126T220053Z/cli-output/episode_straight_706_manifest.json \
  --manifest docs/review_logs/m1d-final-20261126T220053Z/cli-output/episode_straight_707_manifest.json \
  --manifest docs/review_logs/m1d-final-20261126T220053Z/cli-output/episode_straight_708_manifest.json \
  --manifest docs/review_logs/m1d-final-20261126T220053Z/cli-output/episode_straight_709_manifest.json \
  --output-dir /tmp/m1d-parquet-validation
```

The command reports `PASS: validated 10 episode(s)`. Re-running the full release gate
also re-generates these fixtures and invokes the validator:

```bash
python scripts/release_check.py
```

## Evidence package

[`PARQUET_VALIDATION_EVIDENCE.zip`](./PARQUET_VALIDATION_EVIDENCE.zip) contains this
report, the authoritative schema and dictionary, validator implementation and tests,
the final gate's 10 source manifests and all 80 source CSV/Parquet artifacts, decoded
CSV/JSONL and validation reports, the representative seed-42 data and manifest, the
executed release/validation logs, and a SHA-256 inventory of the packaged files.

