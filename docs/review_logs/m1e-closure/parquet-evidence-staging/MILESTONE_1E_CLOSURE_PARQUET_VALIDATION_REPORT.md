# Milestone 1E Closure — Parquet Validation Report

**Status:** Passed local production and standalone validation. Independent technical
review remains required.

## Scope

The final acceptance gate revalidated two groups:

1. Ten fresh CLI-generated smoke episodes, seeds 700–709, with truth/observation,
   acquisition, and operational CSV/Parquet artifacts.
2. Ten previously generated full representative and robustness episodes, seeds
   970–974 and 960–964. These were reused as regression evidence, not described as
   new experiments. Their manifests were rebased to the release-gate copies after
   verifying each copied artifact against its original SHA-256.

The original source reports are retained at:

- `docs/review_logs/m1e-final-20261127T002431Z/parquet-validation/`
- `docs/review_logs/m1e-final-20261127T002431Z/representative-artifacts/parquet-validation/`

The combined portable inventory, comparison evidence, decoded tables, source
artifacts, and schema/footer metadata are in
`MILESTONE_1E_CLOSURE_PARQUET_VALIDATION_EVIDENCE.zip`.

## Results

| Measure | Actual result |
|---|---:|
| Episodes validated | 20 |
| Dataset tables | 80 |
| CSV artifacts | 80 |
| Parquet artifacts | 80 |
| SHA-256 artifact checks passed | 160 / 160 |
| Per-column comparison records | 2,080 |
| Top-level fields compared | 184,420 |
| Nested array elements compared | 59,364 |
| Value mismatches | 0 |
| Null-mask mismatches | 0 |
| Maximum absolute numeric discrepancy | 0 |
| Maximum relative numeric discrepancy | 0 |

The reports use schema version `milestone-1d/v2`, static authoritative Arrow
schemas, and `1e-12` absolute and relative float comparison tolerances. The
standalone validator emitted decoded-from-Parquet JSONL/CSV tables and per-table
Parquet schema and footer metadata for all 20 episodes.

## Validation and integrity

Both ten-episode validation reports have status `passed`. Production artifact
validation and standalone PyArrow validation share the semantic validator. The
current checks enforce exact role inventories and hashes, typed schemas and
nullability, CSV/Parquet value and null-mask parity, complete timelines, valid
sensor sequence history, timestamp causality, LiDAR shape/range, and operational
command references.

The final release gate also completed the actual CLI `split` path. Its manifest
records all 10 generated episodes, nonempty episode-disjoint partitions, exact
scenario-group membership, and `group_disjoint: true`. E-N19 and E-N20 were rejected
by the split process with exit code 2; E-N21 completed with exit code 0 and verified
that repeated scenario-group episodes remained together.

The report does not imply that every original M1E reviewer-side comparison was
independently repeated. The historical reviewer verified 745 inventory hashes and
184,420 fields before this closure; those remain archived evidence. The totals above
are the results from the current local closure gate, including 10 reused episodes
and 10 new CLI smoke episodes.

## Reproduction

From the project root, with the documented development dependencies:

```bash
python -m pip install -e '.[dev]'
python scripts/release_check.py \
  --reuse-evidence-dir docs/review_logs/m1e-final-20261126T233005Z/representative-artifacts
```

The run used Python 3.12.2 and PyArrow 22.0.0. The exact command logs, reports,
inventories, decoded tables, and manifests are included in the companion evidence
ZIP. The overall release result is in
`docs/review_logs/m1e-final-20261127T002431Z/release_gate.json`.

## Limitations

The ten fresh CLI-generated episodes are short smoke episodes and are not nominal
navigation-success trials. The 10 reused full episodes are existing evidence
revalidated locally; they are not newly generated trials. Acceptance remains subject
to independent technical review, and successful file integrity/semantic checks do
not establish general simulator safety or experimental validity.
