# Milestone 1D — Final Runtime and Data Integrity Review

**Review state:** implementation and automated release gate completed; **independent
technical review is still required**. This package does not approve Milestone 1 or
authorize Milestone 2. No cyberattack simulation, detector training, Transformer,
Hybrid A*, MPC, or ROS 2 work was implemented.

## 1. Executive Summary

This final corrective pass preserved the existing navigation algorithms and addressed
the reported runtime, freshness, export-schema, and partition-integrity defects.

Implemented and exercised in the actual runtime:

- The runner and CLI keep physical plant parameters separate from the nominal
  estimator/controller parameters. The intended stop command is nominally bounded;
  the plant independently enforces its physical acceleration and braking limits.
- Every sensor uses the same acquisition path at t=0 and later sampling ticks.
  Delivery queues apply configured latency, reject obsolete/duplicate sequences, and
  expose channel-specific measurement, arrival, decision, and age values to the
  estimator and controller.
- Initialization waits for a usable pose, including recovery from delayed GNSS.
  Initialization timeout is classified at the completed physical-step boundary;
  essential-sensor expiry produces bounded stopping rather than positive acceleration.
- An authoritative, versioned schema defines all four artifact tables, ordered Arrow
  types, nullability, units, and feature categories. Export applies those types;
  canonical JSON is used for nested acquisition values in CSV.
- Production split validation and a separate PyArrow validator read and check the
  actual stored Parquet schema and values, verify artifact hashes, and compare the CSV
  and Parquet representations. Split manifests carry episode-to-scenario-group
  mappings and are independently checked for group leakage.
- The release gate runs the full tests and coverage threshold, Ruff, CLI smoke paths,
  the 25 negative controls, Parquet decoding, robustness probes, and historical and
  held-out navigation suites. Logs and gate datasets are persistent.

The final release gate **passed** with 126 tests, 90.31% line coverage over its defined
simulation/estimator coverage scope, clean Ruff, 25 negative controls, and independent
Parquet validation of 10 generated episodes. Historical and held-out operational
navigation suites each reached 50/50 goals; the matching ideal-state diagnostic suite
also reached 50/50. These are simulator validation results, not a scientific claim or
independent approval.

One referenced source document, `MILESTONE_1D_FINAL_ACCEPTANCE_FIXES.md`, was not
present in the repository. This limitation is included for the reviewer; no missing
requirements are assumed to have been satisfied.

## 2. Reproduced Defects and Before/After Evidence

The “before” column records the actual test-first observations from the correction
pass. The first complete release-gate attempt also exposed two export regressions; its
unmodified failure log is retained. The final gate reran after corrections.

| Defect | Before correction | Runtime correction and evidence | After correction |
|---|---|---|---|
| Stop command leaked physical braking capability | With physical braking settings `0.15` and `0.60 m/s²`, the intended stop command changed to `-0.15` and `-0.60 m/s²`; the nominal request was `-2.0 m/s²`. | `run_episode()` uses the nominal stop limit; the physical plant clamps the realized response. `test_hidden_physical_braking_does_not_change_nominal_stop_command` checks both mismatches, and `test_physical_braking_limit_is_enforced_during_an_actual_stop` checks realized braking. | Both physical cases issue `-2.0 m/s²` intended commands; actual braking remains bounded by the plant's `0.15` or `0.60 m/s²` limit. |
| Initialization deadline equal to episode horizon | At horizon/deadline `1.0 s`, the episode ended as `timeout` rather than `initialization_timeout`. | Terminal checks now run at the completed integration boundary after delivery and physical collision/goal evaluation. `test_initialization_timeout_equal_to_episode_horizon_is_terminal` and arrival-before/at/after tests exercise the boundary. | A fully dropped initial GNSS ends at 20 steps / `1.0 s` with `initialization_timeout`, zero travel, and 21 truth rows. A GNSS arrival exactly at the deadline is processed before timeout classification. |
| Stale GNSS disagreed with controller readiness | At `t=0.05 s`, GNSS was reported stale under its channel limit while the controller still commanded `+1.0 m/s²` under the looser global limit. | `effective_max_age_s()` and `measurement_is_usable()` are shared by receiver, estimator, and readiness logic. `test_expired_gnss_blocks_controller_before_next_scheduled_sample`, global/channel-limit, and inclusive-boundary tests cover the behavior. | A measurement considered expired by the strictest applicable limit is no longer used as fresh input; the controller enters bounded stopping rather than continuing positive acceleration. |
| Schema changes broke legacy pandas comparison and mutated returned truth | The first full run failed `test_csv_parquet_observational_exports` because pandas nullable `Int64` cannot be filled with a string sentinel; `test_reproducible_nominal_episode` failed because export-time dtype normalization mutated the returned truth frame. | Export casts now operate on copies. The CSV/Parquet test normalizes nullable values without changing their typed Parquet representation. The same tests were rerun. | Both regressions pass; export preserves nullable integer identifiers and the public returned truth frame remains deterministic and unchanged by serialization. See the failed and final run logs in [the final release evidence](./docs/review_logs/). |

The historical test-first observations for the freshness and timeout defects were
recorded before runtime changes; the earlier unsuccessful release attempt is available
at [`pytest-coverage.log`](./docs/review_logs/m1d-final-20261126T215107Z/pytest-coverage.log).
It reported 2 failures and 124 passes, with 90.31% coverage. After the corrections, the
same checks passed in the final 126-test run.

## 3. Software Architecture and Separation

```mermaid
flowchart LR
    Scenario[Scenario and map] --> Plant[Physical vehicle state and RK4 plant]
    Plant --> Acquire[Sensor acquisition at scheduled ticks]
    Acquire --> Audit[Clean acquisition audit stream]
    Acquire --> Queue[Per-channel latency and sequence queues]
    Queue --> Receiver[Causal receiver observations]
    Receiver --> Estimator[Nominal observation estimator]
    Estimator --> Controller[Pure-pursuit nominal controller]
    Controller --> Plant
    Plant --> Truth[Offline physical truth]
    Estimator --> Commands[Operational estimates and intended commands]
    Truth --> Offline[Offline evaluation only]
    Audit --> Offline
    Commands --> Offline
```

`run_episode()` advances physical state and the controller in a causal loop. The
acquisition interface samples the physical plant at its configured sampling ticks.
Each immutable message has an acquisition sequence and separate measurement/arrival
times. A delivery queue exposes it only when its arrival time is no later than the
current decision time. The estimator receives usable delivered measurements only;
the controller receives the estimator state and current operational observations.

Truth, acquisition, observations, and operational commands are separate exports.
Truth contains physical state and realized controls and is used only for offline
evaluation. Clean acquisition values and dropout flags are audit-only. Operational
commands record their command-time estimate and message IDs; every referenced message
must exist and must have arrived by the command issue time. The estimator and
controller do not read future truth, clean acquisition values, termination outcomes,
or scenario attack labels.

Key runtime and integrity surfaces:

- [runner.py](./src/secure_robot_navigation/simulation/runner.py): physical loop,
  acquisition/delivery consumption, estimator/controller wiring, terminal ordering,
  serialization, and source/config fingerprints.
- [sensor_clock.py](./src/secure_robot_navigation/simulation/sensor_clock.py):
  deterministic scheduling and shared freshness policy.
- [sensor_messages.py](./src/secure_robot_navigation/simulation/sensor_messages.py):
  immutable acquisitions and sequence/latency delivery queues.
- [nominal.py](./src/secure_robot_navigation/estimation/nominal.py): observation-only
  state estimation.
- [data_schema.py](./src/secure_robot_navigation/data_schema.py): authoritative
  versioned schemas, units, nullability, and feature classes.
- [cli.py](./src/secure_robot_navigation/cli.py): production artifact validation,
  generation, group splitting, and exact episode plotting.
- [validate_parquet_integrity.py](./scripts/validate_parquet_integrity.py):
  independent file-level PyArrow decoding and semantic comparison.

## 4. Authoritative Dataset Schema and Validation

The machine-readable registry is
[`authoritative_dataset_schemas.json`](./schemas/authoritative_dataset_schemas.json);
the prose dictionary is [`data_dictionary.md`](./docs/data_dictionary.md). It defines
the ordered fields and types for truth, observations, acquisition, and operational
tables. Each schema declares Arrow types and nullability; field metadata records units
and feature category. It is not inferred from exported samples.

CSV rows preserve the registered header order. Nullable integer identifiers are
serialized as integers, not floating-point tokens. Empty cells mean null; literal
NaN/Infinity values are rejected. Acquisition `values` and `units` are canonical JSON
objects in CSV and typed structs in Parquet; omitted CSV struct members represent null
Parquet members. CSV/Parquet floating-point comparisons use `1e-12` absolute and
relative tolerance.

Production split validation rejects missing or duplicate artifact paths, missing or
invalid SHA-256 digests, absent files, incorrect schemas, invalid episode IDs/ticks,
inconsistent sampling/delivery timestamps, invalid acquisition/dropout flags, wrong
configured latency, unknown or future command message IDs, and duplicate episodes.
Split validation separately checks exact episode coverage, pairwise episode
disjointness, scenario-group coverage, and pairwise group disjointness.

The independent validator decodes the on-disk Parquet files with PyArrow, compares
decoded rows to CSV, checks causality and message references, and writes decoded CSV
and JSONL, metadata, schema, hashes, JSON report, and Markdown report. The final gate
validated all 10 CLI-generated episodes; the representative seed-42 episode was also
validated independently.

### N01–N25 negative integrity controls

All 25 cases are parameterized in
[`test_m1d_negative_matrix.py`](./tests/integration/test_m1d_negative_matrix.py).
Each mutation is tested against both production split validation and the independent
validator. Hash-correct mutations recompute hashes before validation.

| IDs | Rejected condition |
|---|---|
| N01–N04 | Missing artifact; missing hash; malformed hash; hash mismatch |
| N05–N07 | Missing artifact role; duplicate artifact path; manifest path-list mismatch |
| N08–N10 | Missing schema column; incorrect declared field type; missing nullability metadata |
| N11–N13 | Reordered CSV header; missing CSV column; wrong Parquet field type |
| N14–N18 | Duplicate/noncontiguous truth tick; wrong episode ID; scenario-group mismatch; duplicate observation tick |
| N19–N21 | Measurement after arrival; arrival after decision; inconsistent observation age |
| N22–N25 | Duplicate acquisition key; inconsistent dropout flags; configured-latency mismatch; future sensor message referenced by a command |

The separate split-manifest tests also reject cross-partition scenario-group leakage,
wrong episode-to-group assignments, duplicate episode IDs, and incomplete coverage.

## 5. Automated Testing and Verification

Final recorded test command:

```text
python -m pytest --cov=secure_robot_navigation.simulation
  --cov=secure_robot_navigation.estimation.nominal
  --cov-report=term-missing --cov-report=xml:coverage.xml
  --cov-report=html:coverage-html --cov-fail-under=85
126 passed in 14.97s
Total coverage: 90.31%
```

The command above is captured in
[`pytest-coverage.log`](./docs/review_logs/m1d-final-20261126T220053Z/pytest-coverage.log).
The coverage scope is the simulation package plus nominal estimator; it is not a
claim that every repository package is covered. For example, two legacy sensor
scaffolds have zero coverage and collision code is at 81%; the threshold is aggregate
and was not met by excluding failed tests.

Ruff ran as `python -m ruff check src tests scripts` and reported **All checks passed**:
[`ruff.log`](./docs/review_logs/m1d-final-20261126T220053Z/ruff.log).

The regression inventory includes:

- [`test_m1d_remaining_runtime_fixes.py`](./tests/integration/test_m1d_remaining_runtime_fixes.py):
  independent CLI/runner nominal configuration, plant acceleration and braking,
  nominal stop command isolation, timeout boundary, latency recovery, every-channel
  t=0 dropout, LiDAR initialization, obsolete/duplicate sequence rejection,
  timestamp causality, held/stale status, essential-sensor stopping, and valid-hash
  invalid manifests.
- [`test_m1d_reviewer_findings.py`](./tests/integration/test_m1d_reviewer_findings.py):
  controller configuration isolation, actual latency arrival, startup recovery,
  initial sensor acquisition, and artifact fingerprint/hash checks.
- [`test_m1d_negative_matrix.py`](./tests/integration/test_m1d_negative_matrix.py):
  N01–N25.
- [`test_m1d_parquet_validation.py`](./tests/integration/test_m1d_parquet_validation.py):
  actual typed export decode, wrong-type Parquet, CSV/Parquet mismatch, and manifest
  schema-tampering controls.
- [`test_split_manifest.py`](./tests/unit/test_split_manifest.py): valid group-isolated
  split and rejection of leakage, wrong group assignment, and duplicate IDs.
- The complete existing test set is part of the 126-test coverage command; the final
  logs are the authoritative executed output.

The test-first failures from the initial full run and the passing rerun are retained at
[`m1d-final-20261126T215107Z`](./docs/review_logs/m1d-final-20261126T215107Z/) and
[`m1d-final-20261126T220053Z`](./docs/review_logs/m1d-final-20261126T220053Z/).
An intermediate successful run is also retained at
[`m1d-final-20261126T215203Z`](./docs/review_logs/m1d-final-20261126T215203Z/).

## 6. Nominal Seed-42 Episode

The current source was executed using the included
[`experiment.yaml`](./docs/review_artifacts/m1d-final-release-verified/experiment.yaml)
and the operational controller. The actual result is recorded in the manifest and
truth table.

| Metric | Recorded value |
|---|---:|
| Start `(x, y, heading, speed)` | `(0.0 m, 0.0 m, 0.0 rad, 0.0 m/s)` |
| Goal `(x, y)` | `(8.3218681457 m, -0.0183364681 m)` |
| Map / obstacles | `straight_corridor`; no obstacles; bounds `[-20, 20] m` on x and y |
| Steps / elapsed episode time | 187 / 9.35 s |
| Distance traveled | 8.1407963606 m |
| Final distance to goal | 0.1822916187 m |
| Collision / goal / terminal reason | No / reached / `goal` |
| Minimum obstacle clearance | Unavailable: no obstacles; serialized result is null, not a measured zero |
| Maximum steering angle | 0.1176686823 rad |
| Maximum speed | 1.0 m/s |
| Maximum acceleration | 1.0000000000000002 m/s² (floating-point excess `2.2e-16`; within physical-limit test tolerance `1e-12`) |
| Maximum braking | 0.5186873260 m/s² |
| Trajectory tracking RMSE | 0.28774166697 m |

Representative artifact paths:

- Truth: [`nominal_seed_42.csv`](./docs/review_artifacts/m1d-final-release-verified/nominal_seed_42.csv)
  and [`nominal_seed_42.parquet`](./docs/review_artifacts/m1d-final-release-verified/nominal_seed_42.parquet).
- Observations: [`nominal_seed_42.observations.csv`](./docs/review_artifacts/m1d-final-release-verified/nominal_seed_42.observations.csv)
  and `.parquet` counterpart.
- Acquisition: [`nominal_seed_42.acquisition.csv`](./docs/review_artifacts/m1d-final-release-verified/nominal_seed_42.acquisition.csv)
  and `.parquet` counterpart.
- Operational: [`nominal_seed_42.operational.csv`](./docs/review_artifacts/m1d-final-release-verified/nominal_seed_42.operational.csv)
  and `.parquet` counterpart.
- Episode metadata, roles, schemas, versions, and hashes:
  [`nominal_seed_42_manifest.json`](./docs/review_artifacts/m1d-final-release-verified/nominal_seed_42_manifest.json).
- Visualization:
  [`trajectory_6605d64f3b43-c784b5b71d57-s00000042.png`](./docs/review_artifacts/m1d-final-release-verified/trajectory_6605d64f3b43-c784b5b71d57-s00000042.png).
- Independent decode evidence:
  [`parquet-validation/`](./docs/review_artifacts/m1d-final-release-verified/parquet-validation/).

The separate `0.1 s` release-gate CLI smoke episodes end in timeout by design and are
not counted as nominal navigation successes.

## 7. Nominal and Robustness Validation

The final release gate executed three 50-episode suites across five scenario families
(10 cases per family):

| Suite | Seeds | Goals | Collisions | Timeouts |
|---|---:|---:|---:|---:|
| Historical operational regression | 200–249 | 50/50 | 0 | 0 |
| Held-out operational | 500–549 | 50/50 | 0 | 0 |
| Held-out ideal-state diagnostic | 500–549 | 50/50 | 0 | 0 |

The actual per-episode CSVs are
[`historical-operational.csv`](./docs/review_logs/m1d-final-20261126T220053Z/historical-operational.csv),
[`heldout-operational.csv`](./docs/review_logs/m1d-final-20261126T220053Z/heldout-operational.csv),
and
[`heldout-ideal-state-diagnostic.csv`](./docs/review_logs/m1d-final-20261126T220053Z/heldout-ideal-state-diagnostic.csv).
The diagnostic mode is explicitly labeled and is not substituted for operational
validation.

All four targeted robustness assertions passed; their terminal reasons are important:

| Case | Assertion | Actual terminal/result |
|---|---|---|
| Physical model mismatch and bounds | Passed | Timed out at short horizon; max acceleration `0.10000000000000009 m/s²`; no braking was requested in this case (`0.0 m/s²` observed). Separate actual-stop regression checks physical braking. |
| 200 ms GNSS startup latency | Passed | Recovered after delayed initialization; short stress horizon ended in timeout; 0.5 s run traveled `0.0449999682 m`. |
| Permanent initial GNSS dropout | Passed | Stationary `initialization_timeout` at 0.5 s. |
| Nonintegral horizon | Passed | Expected `ValueError` for `0.075 s` horizon. |

The robustness CSV is
[`robustness.csv`](./docs/review_logs/m1d-final-20261126T220053Z/robustness.csv).
Timeouts in short stress probes are not navigation successes and are not omitted.

## 8. Requirements Traceability

| Requirement area | Runtime implementation | Regression/release evidence | Status |
|---|---|---|---|
| Independent nominal and physical configurations via runner and CLI | `run_episode()`, `load_nominal_vehicle()`, `NominalVehicleConfig` | `test_runner_default_nominal_configuration_is_independent_of_physical_plant`, `test_cli_nominal_config_is_separate_and_passes_configured_controller_gains`, `test_real_cli_loader_passes_independent_nominal_settings_to_runner`; full CLI release gate | Implemented and exercised |
| Physical acceleration and braking constraints | Plant integration in `run_episode()` / Ackermann model | `test_physical_acceleration_and_braking_limits_are_enforced_by_plant`, `test_physical_braking_limit_is_enforced_during_an_actual_stop`; robustness CSV | Implemented and exercised |
| Nominal stop command cannot read hidden plant braking | Runtime intended-control generation | `test_hidden_physical_braking_does_not_change_nominal_stop_command` at two physical braking limits | Implemented and exercised |
| 200 ms startup recovery; deadline precedence | Delivery, estimator initialization, terminal ordering in `run_episode()` | `test_delayed_initial_gnss_recovers_after_arrival_without_early_motion`, `test_initialization_arrival_before_at_or_after_deadline`, equal-horizon timeout regression; robustness CSV | Implemented and exercised |
| Dropout applied to every t=0 sensor | Shared acquisition path in `acquire_sensor_batch()` | Parameterized `test_t0_dropout_is_applied_to_every_sensor`; initial LiDAR scan test | Implemented and exercised |
| Obsolete/duplicate messages rejected | `SensorDeliveryQueue.enqueue()` / `deliver_available()` | `test_sensor_queue_rejects_late_obsolete_and_duplicate_sequences` | Implemented and exercised |
| Per-channel measurement, arrival, decision times and causal message IDs | `consume_deliveries()` and operational export in `run_episode()` | `test_operational_observations_record_channel_specific_causal_timestamps`, delayed sensor command tests | Implemented and exercised |
| Freshness consistency, essential expiry, bounded stop | Shared sensor freshness helpers; runner/controller readiness | `test_expired_gnss_blocks_controller_before_next_scheduled_sample`, inclusive-boundary/limit tests, `test_expired_essential_sensors_cause_bounded_stop_and_terminal_reason` | Implemented and exercised |
| Static authoritative schema and manifest schema enforcement | `data_schema.py`, `_validate_episode_artifacts()` | Hash-correct invalid schema test; N01–N25 | Implemented and exercised |
| CSV/Parquet semantic equality and actual Parquet decoding | Runner export, production validator, standalone `validate_parquet_integrity.py` | Positive standalone decode, schema/CSV mutation tests, 10 generated episode release validation | Implemented and exercised |
| Artifact IDs, hashes, required roles, duplicate episode rejection | `_validate_episode_artifacts()` and `command_split()` | `test_m1d_manifest.py`; N01–N07 and N16/N22 | Implemented and exercised |
| Scenario-group isolated split | `command_split()` and `_validate_split_manifest()` | `test_group_split_validates_real_artifacts_and_keeps_groups_together`, `test_split_manifest_rejects_scenario_group_leakage`, wrong-group and duplicate-ID tests | Implemented and exercised |
| Automated release gate and required evidence | `scripts/release_check.py` | Gate status `passed`; persistent full logs/data in final timestamped directory | Implemented and exercised |

## 9. Remaining Limitations and Review Blockers

- Independent technical approval is pending. Milestone 1 must not be declared approved
  solely because this release gate passed.
- `MILESTONE_1D_FINAL_ACCEPTANCE_FIXES.md` was referenced by the correction material
  but was not found in the repository. Reviewers should supply or confirm that missing
  document before assessing completeness against any unique requirements in it.
- The current seed-42 sample is an obstacle-free straight route; its minimum obstacle
  clearance is unavailable. The five-family validation suites provide broader route
  evidence, but do not prove generalization beyond the configured synthetic scenarios.
- The plant and sensor models are simplified, deterministic/seeded simulation models.
  Swept collision and sensor behavior do not establish hardware safety or continuous-time
  guarantees. Short robustness probes ending in timeout remain limited stress tests.
- Two existing sensor modules remain scaffolds without covered runtime use. The
  aggregate coverage threshold passes, but their zero coverage is disclosed above.
- Historical report packages and prior review outputs remain in the repository.
  Their results predate this final schema/fingerprint pass and must not be represented
  as this pass's test output.
- The worktree is dirty and uncommitted. No Git commit was created.

## 10. Reproducibility and Package Contents

Environment used for this run: Python 3.12.2, macOS 26.4.1 x86_64. Installed
versions: NumPy 1.26.4, SciPy 1.13.1, pandas 2.1.3, PyArrow 22.0.0, Matplotlib
3.8.2, PyYAML 6.0.1, pytest 8.4.2, pytest-cov 7.1.0, and Ruff 0.17.6. The episode
manifest also records Python, NumPy, pandas, and PyArrow versions.

From the repository root:

```bash
python -m pip install -e '.[dev]'
python scripts/export_dataset_schema.py
python scripts/release_check.py
```

Reproduce the representative seed-42 run and its outputs:

```bash
python -m secure_robot_navigation.cli simulate \
  --config docs/review_artifacts/m1d-final-release-verified/experiment.yaml --seed 42
python -m secure_robot_navigation.cli plot \
  --config docs/review_artifacts/m1d-final-release-verified/experiment.yaml \
  --episode-id 6605d64f3b43-c784b5b71d57-s00000042
python scripts/validate_parquet_integrity.py \
  --manifest docs/review_artifacts/m1d-final-release-verified/nominal_seed_42_manifest.json \
  --output-dir docs/review_artifacts/m1d-final-release-verified/parquet-validation
```

Git `HEAD` at evidence capture: `77bf1d613b937c273d77e808ced16207d7bb467f`.
The working tree was dirty; no commit was made. The final release evidence is in
[`m1d-final-20261126T220053Z/`](./docs/review_logs/m1d-final-20261126T220053Z/).

[`MILESTONE_1D_FINAL_REVIEW.zip`](./MILESTONE_1D_FINAL_REVIEW.zip) contains the project
source, tests, configuration, CI and VS Code files, documentation, correction
specifications, authoritative schema, current representative CSV/Parquet data and
manifest, trajectory PNG, independent decoded evidence, and actual failed/intermediate/
passing release logs. A prior final-review ZIP is nested in the archive as historical
evidence. Git history, caches, virtual environments, credentials/secrets, and unrelated
large historical datasets are excluded.

The standalone Parquet validation deliverables are
[`PARQUET_VALIDATION_REPORT.md`](./PARQUET_VALIDATION_REPORT.md) and
[`PARQUET_VALIDATION_EVIDENCE.zip`](./PARQUET_VALIDATION_EVIDENCE.zip). The evidence ZIP
contains the final gate's 10 validated episodes, all decoded table evidence, exact
manifest hashes, the authoritative schema, validator and negative tests, reports,
logs, and a per-file SHA-256 inventory.

**Decision:** stop for independent technical review. Do not implement Milestone 2 until
the reviewer has examined this package and the user explicitly authorizes proceeding.
