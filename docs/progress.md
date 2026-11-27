# Progress

## Milestone 1 — nominal Python simulation

Status: implemented and CPU-tested in the initial workspace.

Executed:

- `python -m pip install -e '.[dev]'`
- `python -m pytest -q` — 11 tests passed
- `ruff check src tests` — passed
- `python -m secure_robot_navigation.cli simulate --config configs/experiment.yaml --seed 42` — seed 42 reached the goal in 254 steps with no collision
- `python -m secure_robot_navigation.cli generate --config configs/experiment.yaml --episodes 20` — generated the 20-episode manifest
- `python -m secure_robot_navigation.cli split --config configs/experiment.yaml` — created disjoint train/validation/test IDs
- `python -m secure_robot_navigation.cli plot --config configs/experiment.yaml` — created `nominal_trajectory.png`

Milestone 1 review package: `MILESTONE_1_REVIEW.md` and
`MILESTONE_1_REVIEW.zip` capture source scope, test evidence, coverage, robustness
limitations, and reproducibility details.

## Milestone 1B — independent review corrections

Status: corrective implementation and validation in progress/completed for the
reviewed source package. Dynamics, SAT collision, actuator, estimator, scenario
families, data separation, split validation, and metrics are implemented.

## Milestone 1C — nominal simulator reliability and data integrity

Status: corrective implementation and validation completed; independent approval pending.

- Sensor schedules use rational/next-event ticks.
- Nominal estimator uses only GNSS, odometry, IMU, and an observation pose prior.
- Reference path projection and pure-pursuit lookahead use cumulative arc length.
- Actuator response uses exact exponential integration.
- Rear-axle overhang and footprint offsets are explicit.
- Truth, observations, operational commands, estimates, and manifests remain separated.
- 34 pytest tests passed.
- Ruff passed.
- Oracle and operational 100–109 suites: 50/50 goal completions each.
- Held-out operational seeds 200–209: 50/50 goal completions, zero collisions.
- Coverage: 72%; the 85% engineering coverage target remains a blocker.

The nominal pure-pursuit bring-up controller is labeled as non-final tracking. Attack,
detector, EKF/MPC, and ROS modules remain future milestones or explicit scaffolds.

## Milestone 1D — final release corrections

Status: implementation and validation evidence prepared; independent approval required.

- Physical and nominal vehicle configurations are typed and isolated.
- Actuator response uses exponential integration with one physical rate constraint.
- Horizon lengths must be integral multiples of the physics timestep.
- Operational control holds before valid GNSS initialization.
- Truth, acquisition, delivered observations, estimator state, and operational commands
  are exported separately.
- Persistent arc-length route progress, rear-axle sweep bounds, and strict plot selection
  are implemented.
- 44 tests passed.
- Implemented core coverage: 89%.
- 200-series 50/50 and 300-series held-out 50/50, oracle and operational, with zero
  collisions and zero timeouts.

## M1D revised release-blocker remediation

Status: implementation and end-to-end blocker regressions completed; independent approval pending.

- Runtime controller receives independent nominal parameters.
- Sensor acquisition and delivered operational interfaces are separate with latency queues.
- Initial t=0 acquisition and 100% GNSS dropout hold are implemented.
- Full episode fingerprints and strict split manifest/hash validation are implemented.
- 50 pytest tests passed.
- Implemented simulation-core coverage: 91%.

## Remaining Milestone 1 runtime corrections

Status: implementation and mandatory release validation complete; independent approval pending.

- Isolated runtime nominal and physical configurations; enforced plant acceleration and
  braking limits.
- Unified t=0 and later sensor acquisition, immutable sequence-aware delayed delivery,
  timestamped causal observations, and bounded startup/stale-sensor behavior.
- Hardened schema/hash/artifact validation and geometry-group partitioning; added
  release-gate coverage for CLI simulate/generate/split/plot and stress/validation runs.
- Focused runtime, reviewer-finding, and manifest regressions pass (35 tests).
- 81 tests passed; Ruff passed; implemented-core line coverage was 90.25% against the
  85% release threshold.
- Frozen operational regression seeds 200–209: 50/50 goals; held-out operational
  seeds 500–509: 50/50 goals; matched ideal-state diagnostic seeds 500–509: 50/50
  goals. Each suite covered five families with 10/10 goals per family, zero recorded
  collisions, and zero recorded timeouts.
- Targeted stress probes passed: physical mismatch bounds, 200 ms startup GNSS latency
  recovery, permanent initial GNSS dropout/controlled stop, and nonintegral horizon
  rejection. Targeted integration tests additionally cover per-channel t=0 dropout,
  expiry, causal IDs/timestamps, and dataset integrity.
- CLI simulate/generate/split/plot and negative manifest tests passed. A short 0.1 s
  CLI smoke episode correctly ended in timeout; this is not counted as a navigation
  success. The separate seed-42 20 s representative run reached its goal without
  collision in 9.35 s.
- Full actual logs and validation CSVs are in
  `docs/review_logs/m1d-final-20261126T212455Z/`; representative datasets, manifests,
  and plots are in `docs/review_artifacts/m1d-final-20261126T212455Z/`.
- `MILESTONE_1D_FINAL_REVIEW.md` and its ZIP are prepared for independent review. No
  Milestone 2 work has begun.

## Final dataset-integrity release pass

Status: implementation and mandatory release checks passed; independent technical
review remains required.

- Added a static versioned Arrow schema registry and generated
  `schemas/authoritative_dataset_schemas.json`; exports now apply its ordered column
  types, nullable integer sequences, canonical JSON CSV structs, and explicit nulls.
- Production split validation and the independent PyArrow validator decode actual
  Parquet, verify exact schemas/hashes, and compare CSV/Parquet row values with
  `1e-12` absolute/relative float tolerances.
- Added N01–N25 invalid-artifact/manifest controls and a split-manifest validator for
  episode coverage and scenario-group isolation.
- Final release gate `docs/review_logs/m1d-final-20261126T220053Z/` passed: 126 tests,
  90.31% implemented-core coverage, Ruff clean, all 25 negative controls, CLI
  simulate/generate/split/plot, and independent validation of 10 generated episodes.
- Historical operational seeds 200–209: 50/50 goals; held-out operational seeds
  500–509: 50/50; matching ideal-state diagnostic seeds 500–509: 50/50. Each suite
  covered five scenario families with 10 cases each and zero collisions/timeouts.
- Four targeted robustness cases passed their assertions. The physical-mismatch and
  200 ms startup-latency probes ended by design in timeout; permanent initial GNSS
  dropout ended in initialization timeout; nonintegral horizon raised the expected
  `ValueError`. These are not navigation successes.
- The first full run exposed two regressions caused by nullable integer export:
  pandas `fillna` with a string rejected `Int64`, and export-time dtype normalization
  mutated the returned truth frame. Both were corrected; the same tests and final
  release gate passed afterward. The original failed run is retained at
  `docs/review_logs/m1d-final-20261126T215107Z/`.
- A separate current seed-42 episode reached its goal in 187 steps / 9.35 s without
  collision; current CSV/Parquet, manifest, trajectory PNG, and independent
  validation outputs are in `docs/review_artifacts/m1d-final-release-verified/`.
- The runtime identity fingerprint now includes the data schema and every simulator,
  sensor timing, actuator, environment, scenario, and estimator module that can affect
  generated results.
- `MILESTONE_1D_FINAL_ACCEPTANCE_FIXES.md`, referenced by the supplied correction
  material, was not present in the repository. This limitation is recorded for the
  independent reviewer; do not infer approval or proceed to Milestone 2.

## Milestone 1E — semantic dataset validation and Parquet evidence

Status: implementation and measured release evidence prepared; independent technical
review requested. Milestone 2 is not implemented.

- Both production split validation and standalone PyArrow validation now use the same
  semantic checks for configured LiDAR geometry/range, acquisition identities and
  timing, selected-value/timestamp consistency, effective sensor freshness, complete
  decision timelines, command intervals, and causal command message references.
- Per-field schema metadata now includes units, feature classes, and isolation reasons.
  Receiver queue `*_status` fields are audit-only; sequence/message IDs are identifiers,
  not model features.
- Final M1E release gate: 155 tests passed; Ruff passed; total line coverage across
  simulation, nominal estimation, and semantic validation was 88.49% (85% minimum).
  66 positive/negative validator executions passed across production and standalone
  validators. Ten CLI-generated and ten representative/robustness episodes passed
  independent Parquet validation.
- Historical operational seeds 200–209: 50/50 goals; 500–509 operational and matched
  ideal-state suites: 50/50 each. Fresh held-out seeds 900–909: 50/50 operational and
  50/50 matched diagnostic goals; no collisions or timeouts in these suites.
- Full-duration representatives (970–974): 5/5 goals without collisions or timeouts.
  Robustness runs (960–964): startup GNSS 200 ms latency, benign LiDAR dropout, and
  physical/nominal mismatch reached the goal; essential odometry loss and initial GNSS
  loss caused bounded controlled stops without collisions/timeouts.
- First evidence preflight errors are preserved: one stopped on invalid mismatch
  geometry, and a second counted the split manifest as an episode manifest. The
  corrected final gate reused, rather than reran, the generated robustness seeds.
- At the original M1E gate, the exact expanded N01–N25 list was unavailable in the
  workspace and was not claimed as executed. The list was later restored in
  `MILESTONE_1E_ACCEPTANCE_CLOSURE.md`; its exact E-N01–E-N25 controls are recorded
  below as closure evidence.
- Reports, validation logs, datasets, manifests, visualizations, and evidence ZIPs are
  delivered as `MILESTONE_1E_REVIEW.md/.zip` and
  `MILESTONE_1E_PARQUET_VALIDATION_REPORT.md`/
  `MILESTONE_1E_PARQUET_VALIDATION_EVIDENCE.zip`. Independent review remains a gate.

## Milestone 1E — acceptance closure

Status: closure corrections and the complete local release gate passed; independent
technical approval remains required. No Milestone 1F or Milestone 2 work was started.

- Restored and read the complete E-N01–E-N25 matrix and
  `MILESTONE_1D_FINAL_ACCEPTANCE_FIXES.md`. The initial M1E unavailability statement
  above describes the earlier gate only; the closure matrix was executed directly.
- Reproduced the duplicate-fresh GNSS defect before the fix: both production and
  standalone validators accepted a previously delivered sequence marked newly
  received/fresh at the next held tick. The corrected shared validator reconstructs
  receiver history from scheduled valid acquisitions, arrival times, and the existing
  queue policy; it rejects the mutation in both paths.
- E-N01–E-N25 all passed: 47 negative evidence rows across production/standalone
  validation and the real CLI split subprocess; eight unmodified/latency/dropout/stale
  positive-control rows also passed. The previous 66 negative/positive control rows
  remain intact and passed.
- Final release gate `docs/review_logs/m1e-final-20261127T002431Z/` passed: 156 tests
  in 30.50 s, Ruff clean, 88.19% combined coverage, and 90% simulation/nominal core
  coverage against the 85% threshold.
- Replayed all five archived nominal validation ranges as regression suites, not as
  new held-out experiments: 250/250 reached goal, with zero recorded collisions or
  timeouts (50 episodes per suite: historical operational, 500-series operational
  and ideal-state diagnostic, and 900-series operational and ideal-state diagnostic).
- Revalidated 20 Parquet episodes (10 short CLI-generated episodes and 10 reused
  full representative/robustness episodes) across 80 tables and 160 artifact files.
  The shared report records 184,420 top-level field comparisons, 59,364 nested-array
  element comparisons, and zero value or null-mask mismatches. Every copied reused
  manifest was rebased to its copied artifacts after verifying the original SHA-256.
- Four robustness probes passed their expected assertions. Physical-mismatch/bounds
  and 200 ms GNSS-latency probes ended with timeout; permanent initial GNSS dropout
  ended with initialization timeout; a nonintegral horizon raised the expected
  `ValueError`. These are expected stress outcomes, not navigation successes.
- Intermediate failed runs and the pre-fix failure are retained under
  `docs/review_logs/m1e-closure/`; the final gate logs and generated evidence are in
  the timestamped directory above. Closure reports and archives are the new
  `MILESTONE_1E_CLOSURE_*` deliverables; original M1E packages remain unchanged.
- Remaining gate: independent technical review and approval. The existing model
  limitations and finite evidence scope remain; this closure does not claim general
  safety or authorize Milestone 2.
