# MILESTONE 1C — Nominal Simulator Reliability and Data Integrity Review

**Review date:** 2026-11-26
**Scope:** M1C corrections only. No Milestone 2 functionality was implemented.

## 1. Independent Review Findings

Milestone 1C addresses critical defects in:

- sensor clock scheduling and sample counts
- observation-only nominal estimation
- reference-path projection and pure-pursuit tracking
- actuator discretization and vehicle constraints
- truth/observation/operational data separation
- data timing, manifest integrity, and exports
- scenario geometry and final held-out validation

Historical M1B evidence remains unchanged: 9/10 straight, 3/10 curved, 0/10
intersection, 10/10 corridor, and 0/10 obstacle; 28 timeouts and no collisions.

## 2. Corrections Implemented

| Area | Implementation |
|---|---|
| Sensor clock | [sensor_clock.py](/Users/user_1/pact/src/secure_robot_navigation/simulation/sensor_clock.py) |
| Nominal estimator | [nominal.py](/Users/user_1/pact/src/secure_robot_navigation/estimation/nominal.py) |
| Path projection | [tracking.py](/Users/user_1/pact/src/secure_robot_navigation/simulation/tracking.py) |
| Actuator | exact exponential in [ackermann.py](/Users/user_1/pact/src/secure_robot_navigation/simulation/ackermann.py) |
| Footprint | rear-axle offsets in [collision.py](/Users/user_1/pact/src/secure_robot_navigation/simulation/collision.py) |
| Episode timing/export | [runner.py](/Users/user_1/pact/src/secure_robot_navigation/simulation/runner.py) |
| Scenario families | [scenario.py](/Users/user_1/pact/src/secure_robot_navigation/simulation/scenario.py) |
| CLI family/manifest behavior | [cli.py](/Users/user_1/pact/src/secure_robot_navigation/cli.py) |

## 3. Sensor Scheduling

`SensorSchedule` uses rational period and physics tick fractions. Commensurate rates
are delivered on exact ticks; noncommensurate rates are delivered on the first physics
tick at or after their next due time. Rates above the physics rate are rejected.

Over 20 s excluding t=0:

- GNSS 10 Hz: 200 samples
- IMU 20 Hz: 400 samples
- odometry 20 Hz: 400 samples
- LiDAR 10 Hz: 200 samples
- 7 Hz: quantized and documented rather than modulo-scheduled

Separate RNG streams remain used for GNSS, IMU, odometry, LiDAR, and feedback.

## 4. Nominal Estimator

The estimator initializes only from a measured pose update or a documented
measurement prior. It performs timestamp-aware predictor/corrector updates:

- constant-speed/IMU heading prediction between observations
- GNSS innovation correction
- wheel-speed correction
- wrapped heading
- missing/late measurement handling
- no hidden state, wheelbase truth, or applied-control dependency

## 5. Reference Path and Pure Pursuit

The tracking module:

- calculates cumulative arc length
- projects estimated position onto segments
- advances monotonically
- selects an interpolated forward lookahead point
- uses actual target distance in curvature
- uses goal distance, configured gain, braking, and steering limits

Curved routes begin tangent to +x. Intersection bounds are normalized. Scenario
geometry is checked for finite, ordered positive-area rectangles.

## 6. Actuator and Physical Reference

Unconstrained actuator response is:

`delta_next = delta + (delta_target-delta)*(1-exp(-dt/tau))`

The result is then subject to steering angle and rate limits only once. `tau=0`
uses the instantaneous bounded target. The vehicle state is rear-axle referenced.
The synthetic footprint uses 0.08 m rear overhang and 0.08 m front overhang.

## 7. Data and Timing

Truth, observations, operational estimates, and commands are exported separately.
Truth has one initial state and one row per completed physical step. Terminal
reason marks the existing final row rather than duplicating state.

Exports include:

- truth `.csv` and `.parquet`
- `.observations.csv` and `.observations.parquet`
- `.operational.csv` and `.operational.parquet`
- detailed episode manifest

## 8. Regression Tests

Final pytest result:

```text
34 tests passed
```

Ruff:

```text
All checks passed!
```

Coverage:

- Total: 72%
- estimator: 94%
- actuator/dynamics: 91%
- collision: 78%
- environment: 81%
- runner: 97%
- sensor clock: 89%
- tracking: 91%

The 85% simulation-core coverage proposal was not reached. This is documented as
a blocker rather than represented as acceptance.

## 9. Oracle and Observation Validation

Development seeds 100–109:

| Family | Oracle success | Oracle collisions | Operational success | Operational collisions |
|---|---:|---:|---:|---:|
| straight | 10/10 | 0 | 10/10 | 0 |
| curved | 10/10 | 0 | 10/10 | 0 |
| intersection | 10/10 | 0 | 10/10 | 0 |
| corridor | 10/10 | 0 | 10/10 | 0 |
| static obstacle | 10/10 | 0 | 10/10 | 0 |

Fresh held-out seeds 200–209, observation-based operational mode:

| Family | Success | Collisions | Timeouts |
|---|---:|---:|---:|
| straight | 10/10 | 0 | 0 |
| curved | 10/10 | 0 | 0 |
| intersection | 10/10 | 0 | 0 |
| corridor | 10/10 | 0 | 0 |
| static obstacle | 10/10 | 0 | 0 |

These are synthetic engineering results, not scientific conclusions.

Seed 42 representative result:

- goal reached
- no collision
- 187 steps
- 9.35 s
- final distance 0.18407227243790378 m
- distance traveled 8.138463433646626 m
- maximum speed 1.0 m/s

## 10. Remaining Limitations

- Coverage remains 72%, below the 85% engineering target.
- Swept collision remains sampled.
- Estimator is nominal and not the later attack-aware EKF.
- Dynamic obstacles remain deferred.
- Some future CLI/config branches require independent review.
- Milestone 2 remains unimplemented.

## 11. Requirements Traceability

The M1C correction file maps as follows:

| Finding | Code | Regression evidence |
|---|---|---|
| Sensor modulo/commensurate scheduling | `sensor_clock.py`, runner | exact-count clock tests |
| Causal estimator | `estimation/nominal.py` | estimator unit tests |
| Arc-length path tracking | `tracking.py` | projection/lookahead tests |
| Stable actuator | `apply_actuator` | tau, no-overshoot tests |
| Rear axle/overhang | `VehicleParams`, collision | parameter and collision tests |
| Truth/operational separation | runner | export integration test |
| CSV/Parquet parity | runner | parity test |
| Five scenario families | `scenario.py` | family/seed tests |
| Pairwise split and actual manifests | `cli.py` | split execution |

## 12. Reproducibility

Environment: Python 3.12.2, macOS Darwin 25.4.0 x86_64.

```bash
cd /Users/user_1/pact
python -m pip install -e '.[dev]'
python -m pytest -q
python -m pytest --cov=secure_robot_navigation --cov-report=term-missing -q
ruff check src tests
python -m secure_robot_navigation.cli simulate --config configs/experiment.yaml --seed 42
python -m secure_robot_navigation.cli generate --config configs/experiment.yaml --episodes 20
python -m secure_robot_navigation.cli split --config configs/experiment.yaml
python -m secure_robot_navigation.cli plot --config configs/experiment.yaml
```

Actual base commit: `77bf1d613b937c273d77e808ced16207d7bb467f`.

## 13. Milestone 2 Readiness

Milestone 1C produces a more correct nominal foundation, but independent approval
is required before Milestone 2. No attacks, Transformer, EKF trust manager,
Hybrid A*, MPC, safety supervisor, or ROS integration was implemented.
