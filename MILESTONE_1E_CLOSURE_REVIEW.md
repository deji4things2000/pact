# Milestone 1E Acceptance Closure Review

**Disposition:** Closure corrections and the local release gate passed. Independent
technical review is still required. This is not authorization to begin Milestone 2.

## Scope and summary

This closure restored and executed the exact E-N01–E-N25 matrix in
[`MILESTONE_1E_ACCEPTANCE_CLOSURE.md`](MILESTONE_1E_ACCEPTANCE_CLOSURE.md), retained
the preceding M1E controls and evidence, and corrected the duplicate-fresh GNSS
observation defect. No controller, navigation, sensor acquisition, or plant behavior
was retuned. The runtime change is an offline semantic-validator check shared by the
production artifact validator and standalone Parquet validator.

The final release gate at
[`docs/review_logs/m1e-final-20261127T002431Z/`](docs/review_logs/m1e-final-20261127T002431Z/)
passed. It records 156 tests passing, Ruff clean, 88.19% combined coverage and 90%
simulation/nominal core coverage. All 25 expanded negative controls passed, as did
the prior 66 control rows. The gate replayed five nominal validation suites (250
episodes total), each with 50/50 goals and zero recorded collisions or timeouts.
Those are regression suites, not newly claimed held-out experiments.

## Duplicate-fresh GNSS defect

The receiver history reconstruction in
[`src/secure_robot_navigation/semantic_validation.py`](src/secure_robot_navigation/semantic_validation.py)
models the existing delivery queue from acquisition records that were scheduled and
valid, their arrival times, and the runtime effective-age policy. It independently
tracks newly received IDs and the selected/held ID. Thus a repeated sequence cannot
be presented as a new delivery, while a held sample remains selected without being
marked fresh again. Scheduled IDs can have gaps; the check does not assume delivered
IDs are contiguous. Production and standalone validation both call the shared
semantic validator.

Regression evidence:

| Phase | Actual result |
|---|---|
| Before correction | `duplicate-fresh-before.log` records the regression test failing because both validators accepted the mutation. |
| After correction | `duplicate-fresh-after-detail.log` records both validators rejecting it with `gnss receiver history has a duplicate, obsolete, or missing newly received sequence`. |
| Regression test | `test_rejects_duplicate_fresh_gnss_message_after_hold` rewrites both CSV and Parquet, refreshes the artifact hashes, and asserts rejection by both validators. |
| Repeatability | The exact regression passed 5/5 isolated repetitions after correction. |

The test and corresponding legitimate inclusive-age cases are in
[`tests/integration/test_m1e_semantic_validation.py`](tests/integration/test_m1e_semantic_validation.py).
The age-boundary fixture now sets sampling and staleness parameters before the
simulation; it no longer retroactively edits a completed episode's manifest.

## Expanded negative-test traceability

Each E-N case is executed by
`scripts/m1e_expanded_negative_matrix.py::run_matrix[case-id]`. E-N01–E-N18 and
E-N22–E-N25 run through both the production episode artifact validator and the
standalone Parquet validator. E-N19–E-N21 execute the real CLI `split` subprocess.
The CSV trace includes exact mutations, original and modified artifact SHA-256
inventories, actual rejection text or process output, execution kind, return code,
and evidence path:
[`expanded_negative_matrix_traceability.csv`](docs/review_logs/m1e-final-20261127T002431Z/expanded_negative_matrix_traceability.csv).

| ID | Mutation | Validation path | Actual result |
|---|---|---|---|
| E-N01 | Parquet-only GNSS numeric value change | Production + standalone | Rejected: CSV/Parquet semantic mismatch at `gnss_x_m`. |
| E-N02 | Parquet-only measurement timestamp change | Production + standalone | Rejected: CSV/Parquet semantic mismatch at `gnss_measurement_time_s`. |
| E-N03 | Parquet-only selected sequence changed to a future acquisition | Production + standalone | Rejected: CSV/Parquet semantic mismatch at `gnss_sequence`. |
| E-N04 | Parquet truth `tick` changed from `int64` to `float64` | Production + standalone | Rejected: Arrow schema differs from authoritative schema. |
| E-N05 | Required Parquet truth `x_m` column removed | Production + standalone | Rejected: Arrow schema differs from authoritative schema. |
| E-N06 | Prohibited `ground_truth_x_m` added to Parquet observations | Production + standalone | Rejected: Arrow schema differs from authoritative schema. |
| E-N07 | Parquet-only null inserted for populated GNSS value | Production + standalone | Rejected: CSV/Parquet null/value mismatch. |
| E-N08 | Parquet-only LiDAR element changed | Production + standalone | Rejected: CSV/Parquet semantic mismatch at `lidar_ranges`. |
| E-N09 | LiDAR array shortened consistently in CSV and Parquet | Production + standalone | Rejected: 35 rays differ from configured 36. |
| E-N10 | Physical timestamp duplicated in both representations | Production + standalone | Rejected: timestamp does not align with physical tick. |
| E-N11 | Observation episode ID changed in both representations | Production + standalone | Rejected: episode ID mismatch. |
| E-N12 | Intermediate observation row removed in both representations | Production + standalone | Rejected: observation timeline incomplete. |
| E-N13 | Truth CSV value changed while Parquet remained unchanged | Production + standalone | Rejected: CSV/Parquet semantic mismatch at `x_m`. |
| E-N14 | Truth Parquet replaced with invalid bytes; hash refreshed | Production + standalone | Rejected: Parquet schema/footer cannot be read. |
| E-N15 | Unknown received GNSS sequence written to both representations | Production + standalone | Rejected: receiver history has a duplicate, obsolete, or missing newly received sequence. |
| E-N16 | Required truth Parquet artifact removed | Production + standalone | Rejected: missing episode artifact. |
| E-N17 | Required artifact hash removed | Production + standalone | Rejected: manifest does not hash every exact artifact. |
| E-N18 | Artifact hash deliberately mismatched | Production + standalone | Rejected: artifact hash mismatch / SHA-256 mismatch. |
| E-N19 | Duplicate episode record submitted to split | CLI split process | Rejected, process exit 2: generated episode IDs contain duplicates. |
| E-N20 | Oracle episode submitted to operational split | CLI split process | Rejected, process exit 2: oracle diagnostic episodes cannot enter operational splits. |
| E-N21 | Two same-group episodes and other groups passed through split | CLI split process + isolation assertion | Accepted only after prevention: process exit 0 and group-isolation assertion true; same-group episodes remain together. |
| E-N22 | CSV-only `Infinity` inserted into truth measurement | Production + standalone | Rejected: CSV NaN/Infinity values are prohibited. |
| E-N23 | Matching CSV and Parquet use the same future GNSS reference | Production + standalone | Rejected: GNSS observation was delivered before arrival. |
| E-N24 | Matching operational CSV/Parquet add prohibited ground-truth field and declaration | Production + standalone | Rejected: operational Arrow schema differs from authoritative schema. |
| E-N25 | Invalid physical timestamp sequence written to both representations | Production + standalone | Rejected: timestamp does not align with physical tick. |

The final trace has 47 E-N execution rows and zero failed rows. It also has eight
passing positive-control rows: an unmodified episode plus benign latency, dropout,
and stale-measurement episodes, each accepted by both validators. The retained
[`parquet_negative_test_results.csv`](docs/review_logs/m1e-final-20261127T002431Z/parquet_negative_test_results.csv)
contains the previous 66 control rows, all passing.

## Verification results

| Check | Actual result |
|---|---|
| Complete pytest/coverage run | 156 passed in 30.50 s. |
| Combined coverage | 88.19% across simulation, nominal estimation, and semantic validation. |
| Original simulation/nominal core scope | 90%; release threshold 85%. |
| Ruff | `ruff check src tests scripts` passed. |
| Focused semantic/Parquet/negative suite | 59 passed. |
| Expanded matrix | 25/25 cases; 47 negative execution rows passed. |
| Existing negative evidence | 66/66 rows passed. |
| CLI path | `simulate`, `generate`, `split`, `plot`, and standalone Parquet validation passed. |
| Dataset validation | 20 episodes; 80 tables; 160 artifact hashes passed. |

Coverage is reported without a per-file threshold. The combined report includes
80% coverage for `semantic_validation.py`; the original simulation/nominal core is
90%. The actuator and base sensor-interface modules remain unexecuted in the
simulation coverage report; they are not hidden by changing the coverage scope.

## Navigation regression suites and robustness

The final gate reran these validation suites:

| Suite | Episodes | Goals | Collisions | Timeouts |
|---|---:|---:|---:|---:|
| Historical operational, seeds 200–209 | 50 | 50 | 0 | 0 |
| 500-series operational regression | 50 | 50 | 0 | 0 |
| 500-series ideal-state diagnostic regression | 50 | 50 | 0 | 0 |
| 900-series operational regression | 50 | 50 | 0 | 0 |
| 900-series ideal-state diagnostic regression | 50 | 50 | 0 | 0 |

Every suite contains 10 episodes in each of the straight, curved, intersection,
corridor, and obstacle families. The 500- and 900-series are described as regression
suites here, not as fresh held-out claims. Existing representative/robustness data
were reused only after copied artifact paths were rebased and all copied artifact
hashes verified; those datasets were then independently revalidated locally.

All four configured robustness assertions passed, with outcomes not to be confused
with goal success:

| Probe | Assertion | Actual terminal outcome |
|---|---|---|
| Physical mismatch and bounds | Passed | `timeout`; metric values `0.10000000000000009` and `0.0`. |
| 200 ms startup GNSS latency | Passed | `timeout` after startup recovery; metrics `0.5` and `0.04499996819976072`. |
| Permanent initial GNSS dropout | Passed | `initialization_timeout`; metrics `0.5` and `0.0`. |
| Nonintegral horizon | Passed | Expected `ValueError` at `0.075 s`. |

These are controlled stress outcomes, not successful nominal navigation episodes.
The evidence does not establish safety beyond the tested deterministic simulator
conditions.

## Parquet and CSV/Parquet evidence

The detailed companion report is
[`MILESTONE_1E_CLOSURE_PARQUET_VALIDATION_REPORT.md`](MILESTONE_1E_CLOSURE_PARQUET_VALIDATION_REPORT.md).
The final gate validated 10 newly CLI-generated smoke episodes (seeds 700–709) and
10 reused full representative/robustness episodes (seeds 960–964 and 970–974).
Combined results:

- 20 episodes; all passed both artifact/schema and semantic validation.
- 80 tables and 160 individual CSV/Parquet artifacts; all 160 SHA-256 checks passed.
- 2,080 per-column comparison records; 184,420 top-level fields and 59,364 nested
  array elements compared.
- Zero value mismatches, zero null-mask mismatches, and zero maximum numeric
  discrepancies in the recorded comparison report.
- CSV/Parquet floats use the authoritative `1e-12` absolute and relative tolerance;
  Arrow schemas and nullability are checked against the static registry.

The CLI split manifest covers all 10 generated episodes, with nonempty, disjoint
partitions and `group_disjoint: true`. E-N21 separately exercises repeated
scenario-group membership through the actual split subprocess.

## Failed attempts and their disposition

Failures are retained in `docs/review_logs/m1e-closure/` and in the timestamped
release directory where applicable:

1. The pre-fix duplicate-fresh regression failed because both validators accepted
   invalid receiver history. This was the reproduced defect; the same mutation now
   fails in both validators.
2. The first wider run after introducing history reconstruction exposed five
   failures: the existing unknown-sequence assertion was reached after a generic
   history error, and four age-boundary fixtures retroactively changed the manifest's
   stale limit rather than configuring the runtime. The next rerun narrowed this to
   the two channel-age fixtures. A reference precheck restored the specific
   unknown-sequence rejection, and the fixtures were changed to configure runtime
   rate/age policy before simulation. The final focused suite passed 59 tests, and
   the duplicate-fresh test passed five consecutive isolated repetitions.
3. The first E-N matrix harness run reported 22/25 cases passing. E-N16 refreshed
   hashes when the intended mutation was a missing artifact, E-N18's expected regex
   did not accept the standalone validator's `SHA-256 mismatch` wording, and E-N19's
   regex did not match the CLI's duplicate-ID wording. The mutations/reason matching
   were corrected; the final matrix passed all 25 cases.
4. An initial full gate passed while copied representative manifests still referred
   to their previous absolute paths. That run is not the final provenance evidence.
   The gate now rebases copied manifests and verifies copied artifact hashes; the
   authoritative final gate was rerun and passed.

No failed episode was discarded or acceptance criterion changed. Intermediate lint
and test-fixture failures were also corrected before the final gate.

## Reproducibility and environment

- Repository HEAD: `77bf1d613b937c273d77e808ced16207d7bb467f`.
- Working tree: dirty; the workspace already contained prior milestone changes.
  Closure changes are uncommitted; no commit was created.
- Python: 3.12.2; macOS 26.4.1, x86_64.
- Installed dependencies: NumPy 1.26.4, SciPy 1.13.1, pandas 2.1.3, PyArrow 22.0.0,
  Matplotlib 3.8.2, PyYAML 6.0.1, pytest 8.4.2, pytest-cov 7.1.0, coverage 7.17.5,
  and Ruff 0.17.6. `fastparquet` is not installed; validation used PyArrow.
- Install in a compatible environment with `python -m pip install -e '.[dev]'`.

Reproduce the closure from the repository root:

```bash
python -m pytest -q
ruff check src tests scripts
python scripts/release_check.py \
  --reuse-evidence-dir docs/review_logs/m1e-final-20261126T233005Z/representative-artifacts
```

The release command regenerates a timestamped log directory, executes all five
nominal regression suites, runs the exact expanded matrix and retained controls,
validates CLI-generated and reused artifacts, and writes the new split/Parquet
evidence. The authoritative run is
`docs/review_logs/m1e-final-20261127T002431Z/`; its `release_gate.json` records
`status: passed`.

## Review package contents and open gate

`MILESTONE_1E_CLOSURE_REVIEW.zip` contains source, tests, scripts, configuration,
schemas, milestone references, actual final-gate logs, the expanded matrix
traceability and mutation evidence, representative datasets, manifests, decoded
Parquet tables, schema/footer records, and comparison reports. The separate
`MILESTONE_1E_CLOSURE_PARQUET_VALIDATION_EVIDENCE.zip` contains the portable
Parquet-specific evidence bundle. Both packages are new; the original M1E review and
Parquet evidence packages were not overwritten.

No known closure requirement remains unexecuted. Independent technical review and
approval remain the only next gate. Do not start Milestone 1F or Milestone 2 before
that approval.
