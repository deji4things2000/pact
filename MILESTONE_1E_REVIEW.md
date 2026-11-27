# Milestone 1E — Independent Technical Review Package

**Status:** implementation and validation evidence prepared; independent technical
review requested. This report does not approve Milestone 1 or authorize Milestone 2.

## 1. Executive Summary

Milestone 1E addresses semantic dataset-validation and Parquet-evidence defects while
preserving the verified navigation foundation. The production split validator and
standalone PyArrow validator now call the same semantic checks over decoded episode
tables. Validation covers sensor acquisition/observation identity and timing, LiDAR
array structure and range, complete decision timelines, effective freshness,
command timing and message references, and feature-field classification.

The final automated release gate passed 155 tests, Ruff, and 88.49% combined
line coverage across simulation, nominal estimation, and semantic validation. The
fresh 900–909 nominal suite completed 50/50 operational and 50/50 matched
ideal-state-diagnostic episodes, across five scenario families, with no collision or
timeout. Ten CLI-generated episodes and ten representative/robustness episodes passed
independent Parquet validation.

**Outstanding:** the exact M1E-expanded N01–N25 negative-control case list referred to
in the supplied task material was not present as a standalone workspace file or in
the current handoff. The executed matrix is the retained M1D N01–N25 set augmented
with semantic controls S01/S01b/S02–S06. Results must not be interpreted as proof
that an unavailable M1E-specific list has been run. An earlier prerequisite document,
`MILESTONE_1D_FINAL_ACCEPTANCE_FIXES.md`, is also absent. Independent review must
resolve the exact required matrix before Milestone 1 can be considered fully accepted.

No cyberattack simulation, detector training, Hybrid A*, MPC, or ROS 2 work was
performed.

## 2. Repository Structure

The package contains the full source, configs, tests, and docs; principal paths:

```text
.
├── PROJECT_SPECIFICATION.md
├── README.md
├── MILESTONE_1E_REVIEW.md
├── MILESTONE_1E_PARQUET_VALIDATION_REPORT.md
├── configs/
│   ├── experiment.yaml
│   ├── nominal_vehicle.yaml
│   ├── sensors.yaml
│   └── vehicle.yaml
├── docs/
│   ├── architecture.md
│   ├── data_dictionary.md
│   ├── decisions.md
│   ├── experiment_protocol.md
│   ├── progress.md
│   └── review_logs/m1e-final-20261126T233005Z/
├── schemas/
│   └── authoritative_dataset_schemas.json
├── scripts/
│   ├── m1e_generate_evidence.py
│   ├── m1e_negative_evidence.py
│   ├── nominal_validation.py
│   ├── release_check.py
│   ├── robustness_validation.py
│   └── validate_parquet_integrity.py
├── src/secure_robot_navigation/
│   ├── cli.py
│   ├── data_schema.py
│   ├── semantic_validation.py
│   ├── estimation/nominal.py
│   └── simulation/
│       ├── ackermann.py
│       ├── collision.py
│       ├── environment.py
│       ├── runner.py
│       ├── scenario.py
│       ├── sensor_clock.py
│       └── sensor_messages.py
└── tests/
    ├── integration/
    │   ├── test_m1e_semantic_validation.py
    │   ├── test_m1d_negative_matrix.py
    │   ├── test_m1d_parquet_validation.py
    │   └── test_m1d_remaining_runtime_fixes.py
    └── unit/
```

`semantic_validation.py` is implemented and used by both production splitting and
standalone review. `data_schema.py` and the JSON schema registry define typed exported
tables and feature policy. `scripts/validate_parquet_integrity.py` decodes stored
Parquet and CSV, validates footer/schema evidence, and emits reports. The nominal
simulation and sensor runtime modules remain the operational implementation.

Future attack injection, trained detectors, EKF trust management, Hybrid A*, MPC, and
ROS 2 integration remain unimplemented and out of scope.

## 3. Software Environment

| Component | Observed version |
|---|---|
| Python | 3.12.2 |
| OS | macOS 26.4.1, x86_64 |
| NumPy | 1.26.4 |
| SciPy | 1.13.1 |
| pandas | 2.1.3 |
| PyArrow | 22.0.0 |
| Fastparquet | Not installed |
| Matplotlib | 3.8.2 |
| PyYAML | 6.0.1 |
| pytest | 8.4.2 |
| pytest-cov | 7.1.0 |
| Ruff | 0.17.6 |

Install and validate:

```bash
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
python -m pip install -e '.[dev]'
python -m pytest -q
ruff check src tests scripts
```

For the full release gate, including new held-out operational/diagnostic suites:

```bash
python scripts/release_check.py --log-root docs/review_logs
```

To revalidate existing already-generated representative and robustness seeds without
rerunning those episodes:

```bash
python scripts/release_check.py \
  --log-root docs/review_logs \
  --reuse-evidence-dir docs/review_logs/m1e-final-20261126T232252Z/representative-artifacts
```

## 4. System Architecture

```mermaid
flowchart LR
  Truth[Physical simulation truth] --> Acquisition[Sensor acquisition and noise]
  Acquisition --> Queue[Latency / delivery queue]
  Queue --> Observation[Operational observations at decision time]
  Observation --> Estimator[Nominal state estimator]
  Estimator --> Controller[Pure-pursuit controller]
  Controller --> Commands[Operational command / estimate table]
  Commands --> Plant[Physical vehicle dynamics]
  Plant --> Truth
  Truth --> TruthTable[Offline truth table]
  Acquisition --> Audit[Acquisition audit table]
  TruthTable --> Validator[Production + standalone validators]
  Audit --> Validator
  Observation --> Validator
  Commands --> Validator
  Validator --> Dataset[CSV / Parquet / manifests / reports]
```

`run_episode()` remains the simulation owner. The sensor pipeline records acquisition
messages with channel sequence, measurement time, arrival time, validity, and values.
Only messages available by decision time are exposed to the observation/estimator
path. Truth and the clean acquisition log are separate from operational observations
and commands. The split path and standalone validator both decode the persisted
four-table dataset before validation.

## 5. Semantic and Mathematical Implementation

Milestone 1E changes dataset-validation semantics, not the navigation equations.
The physical model, RK4 integration, actuator limits, nominal estimator, and
pure-pursuit equations are unchanged from the M1D implementation and are documented
in [PROJECT_SPECIFICATION.md](PROJECT_SPECIFICATION.md) and the historical M1D review.
This milestone validates the runtime data relationships rather than re-estimating
vehicle dynamics.

The shared semantic validator uses:

- **Causality:** selected/received message arrival time must be no later than its
  observation decision time (tolerance `1e-10 s` in semantic checks).
- **Freshness:** `valid` is recomputed by `measurement_is_usable()` using
  `effective_max_age_s(channel_limit, essential_limit)`. The age boundary is inclusive
  with a `1e-12 s` scheduling tolerance.
- **Observation timeline:** ticks must be exactly `0..steps` in order, and decision
  time must match the corresponding truth timestamp.
- **Message identity:** each sequence resolves to a unique acquisition key for the
  same channel; selected measurement/arrival timestamps and observed values must match
  that acquisition row.
- **LiDAR:** each valid acquisition/operational scan has the configured ray count and
  finite distances in `[0, max_range_m]`.
- **Command interval:** each command interval maps to adjacent truth ticks, starts at
  its issue/estimator decision time, has positive duration, and references the sensor
  sequences selected by that decision observation.
- **Acquisition schedule:** sequence keys are unique and increasing; acquisition tick,
  timestamp, configured latency, and episode ID are consistent.

Implementation functions: `validate_episode_semantics()` in
`src/secure_robot_navigation/semantic_validation.py`;
`_validate_episode_artifacts()` in `src/secure_robot_navigation/cli.py`;
`validate_episode()` and `_parquet_metadata_document()` in
`scripts/validate_parquet_integrity.py`; `effective_max_age_s()` and
`measurement_is_usable()` in `src/secure_robot_navigation/simulation/sensor_clock.py`.

## 6. Configuration Parameters

| Category | Parameter | Value | Unit | Source |
|---|---|---:|---|---|
| Vehicle | wheelbase | 0.26 | m | `configs/vehicle.yaml` |
| Vehicle | timestep | 0.05 | s | `configs/vehicle.yaml` |
| Vehicle | steering limit | 0.5235987756 | rad | `configs/vehicle.yaml` |
| Vehicle | steering rate limit | 1.0 | rad/s | `configs/vehicle.yaml` |
| Vehicle | maximum speed | 1.0 | m/s | `configs/vehicle.yaml` |
| Vehicle | maximum acceleration / braking | 1.0 / 2.0 | m/s² | `configs/vehicle.yaml` |
| Vehicle | footprint length / width | 0.42 / 0.30 | m | `configs/vehicle.yaml` |
| Nominal controller | wheelbase | 0.26 | m | `configs/nominal_vehicle.yaml` |
| Nominal controller | lookahead | 0.8 | m | `configs/nominal_vehicle.yaml` |
| Nominal controller | speed gain | 1.5 | 1/s | `configs/nominal_vehicle.yaml` |
| GNSS | rate / noise std | 10 / 0.03 | Hz / m | `configs/sensors.yaml` |
| IMU | rate / yaw-rate noise / accel noise | 20 / 0.01 / 0.05 | Hz / rad/s / m/s² | `configs/sensors.yaml` |
| Odometry | rate / speed noise | 20 / 0.02 | Hz / m/s | `configs/sensors.yaml` |
| LiDAR | rate / rays / range | 10 / 36 / 8.0 | Hz / count / m | `configs/sensors.yaml` |
| Steering feedback | rate | 20 | Hz | `configs/sensors.yaml` |
| Simulation validation | duration / goal tolerance | 20 / 0.20 | s / m | `scripts/nominal_validation.py` |
| Parquet comparison | absolute / relative tolerance | `1e-12 / 1e-12` | numeric | `src/secure_robot_navigation/data_schema.py` |

Scenario representative and stress configurations are recorded in
`representative-artifacts/config_snapshot.yaml` inside the review log directory.
The robustness script also contains explicit stress parameters; those are not silently
substituted for nominal settings.

## 7. Dataset and Logging

The authoritative `milestone-1d/v2` registry defines four tables: physical truth,
operational observations, acquisition audit records, and operational commands/
estimates. Each episode has eight CSV/Parquet artifacts and a manifest with exact
role paths, hashes, IDs, configuration identity, and typed schemas. See
[docs/data_dictionary.md](docs/data_dictionary.md) for the field-level dictionary,
null rules, units, and feature isolation.

The final release independently validated 20 episodes (160 data artifacts). The
representative data includes all five scenario families and a group-isolated
train/validation/test manifest. The five robustness cases are retained even when the
expected result is a controlled stop. Per-episode and per-file metadata, actual
Parquet footer reports, decoded-from-Parquet CSV/JSONL, inventory, and hashes are
inside the M1E review evidence ZIP.

Random seeds:

- Historical regression: 200–209.
- Earlier held-out regression: 500–509.
- Fresh held-out: 900–909, operational and matched ideal-state diagnostic.
- CLI artifact validation: 700–709.
- Full-duration representatives: 970–974.
- Robustness artifacts: 960–964.

Seeds 950–954 were used by a preflight that completed five representative episodes
before failing while constructing an invalid physical mismatch. That first attempt is
preserved; it is not included in the final report denominator. Robustness seeds
960–964 were generated once and reused by the final gate rather than rerun.

Potential leakage is explicitly documented: truth and acquisition audit values are not
operational features; message and sequence IDs are identifiers; receiver `*_status`
fields can reveal queue state and are classified `operational_audit_field`. The M1E
feature allowlist and rationales are emitted in the authoritative schema document and
Parquet feature-isolation CSV.

## 8. Testing and Verification

Final release command:

```text
python scripts/release_check.py --log-root docs/review_logs --reuse-evidence-dir docs/review_logs/m1e-final-20261126T232252Z/representative-artifacts
```

Actual final results, from
[`pytest-coverage.log`](docs/review_logs/m1e-final-20261126T233005Z/pytest-coverage.log):

```text
155 passed in 30.71s
Required test coverage of 85% reached. Total coverage: 88.49%
```

The 88.49% is combined coverage for simulation, nominal estimation, and semantic
validation. `semantic_validation.py` itself was 79% covered; the suite-level threshold
is met, but its module-only coverage is a review item rather than concealed.
[`ruff.log`](docs/review_logs/m1e-final-20261126T233005Z/ruff.log) reports
`All checks passed!`.

The focused semantic suite covers LiDAR length/value failures; unknown sequences;
missing, duplicate, reordered, and incomplete observation ticks; malformed command
intervals; freshness contradictions; selected-value/timestamp mismatch; command
reference mismatch; and inclusive/expired age boundaries. Existing M1D tests cover
manifest/hash/schema failures, latency, runtime sensor behavior, and split isolation.
Coverage and test output are retained as logs and XML/HTML artifacts.

The initial six semantic regressions were run before implementation and all failed
because neither validator raised for those mutations. The captured before-fix output is
[`regression_before.log`](docs/review_logs/m1e-semantic/regression_before.log); the
same cases now pass in both validators.

Important untested or incompletely evidenced behaviors: the exact supplied M1E
expanded N01–N25 case list cannot be audited against this package because its exact
case definitions were unavailable in the workspace handoff. The field-specific
semantic module coverage is 79%, and these synthetic tests do not establish hardware
sensor validity, real-world safety, or model generalization.

## 9. Nominal Simulation Results

Fresh held-out seeds `900–909` used the five scenario families in operational mode,
and the same family/seed pairs in `ideal-state-diagnostic` mode:

| Suite | Episodes | Goals | Collisions | Timeouts | Per-family result |
|---|---:|---:|---:|---:|---|
| M1E held-out operational | 50 | 50 | 0 | 0 | 10/10 in each of 5 families |
| Matched ideal-state diagnostic | 50 | 50 | 0 | 0 | 10/10 in each of 5 families |

The CSVs preserve every episode and its distance, RMSE, clearance, speed, steering,
acceleration, and braking metrics:

- [`m1e-heldout-operational.csv`](docs/review_logs/m1e-final-20261126T233005Z/m1e-heldout-operational.csv)
- [`m1e-heldout-ideal-state-diagnostic.csv`](docs/review_logs/m1e-final-20261126T233005Z/m1e-heldout-ideal-state-diagnostic.csv)

The representative full-duration seed set `970–974` reached all five goals without
collisions or timeouts. Its per-episode data are in the representative folder in the
M1E ZIP.

## 10. Robustness Verification

| Condition | Seed | Result | Collision / timeout | Notes |
|---|---:|---|---|---|
| GNSS startup latency 200 ms | 960 | Goal | No / No | Startup remained stationary until delivery; then completed. |
| Benign LiDAR dropout | 961 | Goal | No / No | 100% LiDAR dropout; nominal controller completed. |
| Essential odometry loss | 962 | Controlled stop | No / No | `essential_sensor_expired:odometry`; no traveled distance. |
| Physical/nominal mismatch | 963 | Goal | No / No | Plant wheelbase, actuator time constant, accel/brake limits varied. |
| Initial GNSS dropout | 964 | Controlled stop | No / No | `initialization_timeout`; remained stationary. |

The additional historical targeted stress script also passed its assertions. Its
physical-mismatch and 200 ms latency probes ended in timeout by design; permanent
initial GNSS dropout ended in initialization timeout; the nonintegral horizon raised
the expected `ValueError`. These are not navigation successes and remain separately
logged in [`robustness.csv`](docs/review_logs/m1e-final-20261126T233005Z/robustness.csv).

## 11. Technical Decisions and Limitations

- Production and standalone validation share the same semantic function to reduce
  drift; the standalone path still independently reads CSV and stored Parquet.
- Field status is split from observable validity/freshness: detailed queue-state
  labels are audit-only, whereas selected sequence IDs are identifiers.
- CSV/Parquet comparison uses the pre-existing `1e-12` tolerances. No thresholds were
  changed after observing validation results.
- Two evidence preflights failed. The first used invalid mismatch geometry and the
  second counted `split_manifest.json` as an episode manifest. Both failures are
  preserved under `docs/review_logs/`; the final gate reused the resulting robustness
  data and excluded the split manifest.
- The standalone validator keeps legacy decoded filenames for compatibility while
  also producing explicit `decoded_from_parquet` outputs.
- `MILESTONE_1D_FINAL_ACCEPTANCE_FIXES.md`, referenced by earlier correction material,
  remains unavailable in the repository. The exact expanded M1E N01–N25 case list is
  likewise not available as a standalone file in the current handoff.
- The working tree is dirty with pre-existing and current milestone files; no files
  were reverted, and no commit was created. Historical review reports and ZIPs remain
  present and were not overwritten.

## 12. Requirements Traceability

| Requirement | Runtime implementation | Regression/evidence | Status |
|---|---|---|---|
| Validate operational LiDAR dimensions/ranges | `validate_episode_semantics()` | S01/S01b; invalid array/value parameterization | Passed |
| Validate acquisition LiDAR dimensions/ranges | Shared semantic validator | S02; Parquet evidence | Passed |
| Resolve selected/received sequence references | Shared semantic validator | S03; command-reference tests | Passed |
| Match values and timestamps to acquisition | Shared semantic validator | Selected GNSS value/time tests | Passed |
| Require every observation tick, in order | Shared semantic validator | S04; missing/duplicate/reordered cases | Passed |
| Validate freshness and missingness relationships | Shared validator + sensor clock helpers | S06; inclusive/expired age tests | Passed |
| Validate command interval and message causality | Shared semantic validator | S05; interval/reference tests | Passed |
| Preserve CSV/Parquet typed schema and equality | `data_schema.py`, standalone validator | 20 episodes; zero mismatches/null mismatches | Passed |
| Capture actual Arrow schema/footer evidence | `_parquet_schema_document()`, `_parquet_metadata_document()` | Per-file JSON and schema CSV | Passed |
| Isolate feature fields and explain policy | `classify_field()`, `feature_class_reason()` | Schema registry, feature report, test | Passed |
| Positive and invalid controls across both validators | `m1e_negative_evidence.py` | 66 records, all expected results/reasons | Passed for executed cases |
| Exact M1E-expanded N01–N25 control list | Not available in handoff | No exact list to compare | **Open** |
| Representative scenario datasets and split | `m1e_generate_evidence.py` | Five families; group split validated | Passed |
| Robustness datasets and outcomes | Evidence generator + robustness script | Five conditions; all retained | Passed with two controlled-stop outcomes |
| Fresh held-out operational/diagnostic validation | `nominal_validation.py` | Seeds 900–909; 50/50 each mode | Passed |
| Repeatable automated release gate | `scripts/release_check.py` | Final `release_gate.json` status passed | Passed |
| Update docs and stop before M2 | README, progress, decisions, architecture, data dictionary | This report and release artifacts | Independent review required |

## 13. Milestone 2 Readiness

The navigation foundation and this executed semantic-validation set have strong
reproducible evidence, but **do not proceed to Milestone 2 yet**. Independent review
must resolve the exact M1E-expanded N01–N25 matrix and assess the 79% module-only
semantic-validator coverage. The complete historical correction document
`MILESTONE_1D_FINAL_ACCEPTANCE_FIXES.md` is also still absent. This report is the
handoff point; no M2 implementation has begun.

## 14. Reproducibility

| Item | Value |
|---|---|
| Git HEAD | `77bf1d613b937c273d77e808ced16207d7bb467f` |
| Working tree | Dirty; existing source/docs and milestone artifacts are uncommitted |
| Final gate | `docs/review_logs/m1e-final-20261126T233005Z/` |
| Source fingerprint in Parquet reports | `53b802ccbe9fd99d39cbb337e8e3b0dda56b59b6a836169e68e9af43a78f3183` |
| Environment | Python 3.12.2; macOS 26.4.1 x86_64 |

Reproduce the full gate with fresh generated representative/stress episodes:

```bash
python scripts/release_check.py --log-root docs/review_logs
```

The final recorded gate used the `--reuse-evidence-dir` command in Section 3 to avoid
rerunning fixed robustness seeds. Held-out suites, CLI tests, negative controls,
coverage, lint, and Parquet validation were rerun. Main report links and evidence
archive hashes are recorded in the accompanying ZIP inventory.
