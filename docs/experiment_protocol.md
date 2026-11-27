# Milestone 1 Experiment Protocol

Use `configs/experiment.yaml`, seed 42, and the nominal straight scenario for the
CPU-only smoke run. Export CSV and Parquet, record the episode manifest, and plot the
trajectory. This protocol validates nominal bring-up only and does not claim trained
detectors, attacks, or navigation findings.

## Milestone 1C frozen validation protocol

Development cases use old seeds 100–109 only. They do not participate in final
independent held-out results.

### Scenario families

- straight
- curved
- intersection
- corridor
- static obstacle

### Fixed acceptance proposal

The engineering gate is:

- at least 9/10 goal completions in each feasible family
- zero collisions
- exact 200 GNSS and 400 IMU/odometry samples over 20 s excluding t=0
- no schema, timestamp, manifest, or CSV/Parquet integrity defects

These values are engineering proposals, not scientific conclusions.

### Execution order

1. Unit and regression tests.
2. Ideal-state-diagnostic controller on matched seeds.
3. Observation-based nominal controller on identical scenarios.
4. Fresh held-out seeds 200–209.
5. Record every timeout, controlled stop, infeasibility, collision, error, and clearance.

## Milestone 1D frozen release protocol

The final implementation identity and thresholds were frozen before running the
following suites:

- Regression: seeds 200–209, ten episodes per family, operational mode.
- Held-out: seeds 300–309, ten episodes per family, operational mode.
- Oracle fault isolation: seeds 300–309, ten episodes per family.
- Required gate: at least 9/10 goal completions per family, zero collisions,
  zero recorded timeouts for feasible no-attack scenarios.

M1D also requires:

- 85% line coverage on the implemented simulation/nominal-estimator core
- exact sensor scheduler counts
- integral horizon ratios
- no hidden fields in operational exports
- strict manifest hash and partition validation

## M1D remaining-runtime-fixes frozen protocol

This protocol is frozen before the remaining-runtime-fixes validation runs. The
implementation includes the independent nominal defaults in `configs/nominal_vehicle.yaml`,
the physical plant settings in `configs/vehicle.yaml`, and the benign sensor settings in
`configs/sensors.yaml`. No attack injection or training is in scope.

- Historical regression suite: operational seeds 200–209, ten per scenario family.
- Fresh held-out suite: operational seeds 500–509, ten per scenario family.
- Matched controller diagnostic: `ideal-state-diagnostic` seeds 500–509.
- Nominal gate: at least 9/10 goal completions per family and zero recorded collisions;
  every timeout, hold, and failure remains in the output.
- Targeted stress: physical wheelbase/actuator/acceleration mismatch, 200 ms initial
  GNSS latency, permanent initial GNSS dropout, and nonintegral horizon rejection.
  Stress cases are reported separately and are not included in nominal success rates.
- Release checks use fresh temporary output directories. The submitted validation logs
  remain the record of this source identity and are not silently replaced by reruns.

## Milestone 1E frozen validation protocol

The Milestone 1D final review prose described seeds `200–249` and `500–549`, but
inspection of the actual per-episode CSVs and manifests shows the executed suites were
ten seeds per family (`200–209` and `500–509`), reused across the five families:
`10 seeds × 5 families = 50 episodes`. The earlier 500-series seeds are historical
regression evidence, not fresh held-out results. The historical review documents are
preserved; this correction records the actual experiment provenance.

Seed-range audit found `800–809` already used in the Milestone 1D short CLI artifact
gate. The frozen fresh held-out range is therefore `900–909`, used once per family for
ten scenarios in each of five families. The operational suite and matched
`ideal-state-diagnostic` suite use identical family/seed pairs. They are reported
separately. Engineering acceptance remains at least 9/10 operational goals per family
and zero collisions in feasible nominal scenarios; every timeout, collision, and
controlled stop remains in the output.

The first artifact-generation preflight completed the five representative episodes
with seeds `950–954`, then stopped before any robustness episode because its
deliberately mismatched vehicle geometry was inconsistent. Those partial results and
the actual error are retained in the failed preflight log directory. To avoid reusing
those seeds, final full-duration representative artifacts use fresh seeds `970–974`
(one per family); robustness artifact seeds are `960–964` (startup GNSS latency, benign LiDAR dropout,
essential odometry loss/expiry, physical/nominal mismatch, and initialization
timeout). These artifacts do not enter the held-out success denominator. No thresholds
will be adjusted after observing results.
