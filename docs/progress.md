# Project progress

## Current status

Milestones 1A–1E are complete and independently accepted for the simulation-only
Milestone 1 scope. The accepted implementation and its research evidence are
preserved; this maintenance task does not change simulation algorithms. Milestone 2
is planned but has not been implemented.

The acceptance decision, scope, evidence provenance, source/configuration identities,
and limitations are in
[`milestone_1_acceptance.md`](milestones/milestone_1_acceptance.md). The repository
cleanup and verification record is in
[`milestone_1_baseline_preservation.md`](milestones/milestone_1_baseline_preservation.md).
Historical reviews, specifications, logs, datasets, and closure packages are
preserved in the external archive described by
[`archive_inventory.md`](milestones/archive_inventory.md).

## Milestone 1 development record

- **1A — nominal simulation foundation:** implemented a seeded Ackermann simulation,
  configuration, CSV/Parquet output, and a CPU test workflow. The initial seed-42
  smoke episode reached the goal without collision. The original review package and
  actual test output are retained in the archive.
- **1B — simulator and navigation review corrections:** added/verified physical
  dynamics, actuator bounds, swept collision checks, nominal observation-based
  navigation, scenario families, and separated truth/observation data. Historical
  nominal validation results are archived.
- **1C — timing and tracking corrections:** corrected sensor scheduling, nominal
  estimation, route geometry, and pure-pursuit tracking. Ideal-state diagnostics and
  observation-based operation were separately exercised.
- **1D — runtime and dataset-integrity corrections:** isolated plant and nominal
  configurations; enforced physical acceleration/braking; implemented causal
  acquisition and delivery, initialization recovery, freshness/expiry behavior,
  versioned schemas, artifact hashes, and scenario-group partitioning. Regression
  tests cover the reproduced defects.
- **1E — semantic acceptance closure:** corrected duplicate-fresh GNSS receiver
  history validation, executed E-N01–E-N25 through the required validator/CLI paths,
  and integrated them into the release gate. Historical failed attempts and
  before/after evidence remain in the archive.

These are engineering milestone descriptions, not claims that unimplemented
detectors, attacks, planners, or hardware transfer have been validated.

## Accepted release evidence

The submitted final gate reported 156 passing tests, 90% simulation/nominal core
coverage, 88.19% combined coverage, clean Ruff, and five regression suites totaling
250/250 operational or diagnostic navigation goals without recorded collisions or
timeouts. The five suites are archived regression evidence, not new independent
trials from this cleanup.

The closure Parquet report recorded 20 validated episodes, 80 tables, 160 checked
CSV/Parquet artifacts, 184,420 top-level fields, 59,364 nested array elements, and
zero mismatches. The expanded negative matrix passed 25/25 cases; prior controls and
positive controls were retained. These numbers are submitted execution evidence.
Independent reviewers separately verified the results listed in the acceptance
record; the two evidence classes are not conflated.

All commands, measured outcomes, limitations, and historical failures remain
traceable through the archive inventory. Do not edit acceptance thresholds after
observing results.

## Next milestone

Milestone 2 may be considered only after the accepted baseline is preserved and the
user explicitly authorizes implementation. The proposal's attack injection,
Transformer training, Hybrid A*/MPC, and ROS 2 work are outside the current code and
were not introduced by the cleanup.
