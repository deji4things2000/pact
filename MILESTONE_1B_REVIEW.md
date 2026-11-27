# MILESTONE 1B — Independent Review Corrections

**Review date:** 2026-11-26  
**Base implementation:** commit `77bf1d613b937c273d77e808ced16207d7bb467f`  
**Scope:** corrective work only. Milestone 2, Hybrid A*, MPC, Transformer training, and ROS 2 integration are not implemented.

## 1. Independent Review Findings

The independent findings identified incorrect velocity saturation, incomplete
polygon collision, flawed actuator lag, truth-coupled control, pre/post-integration
timestamp ambiguity, limited scenario support, mixed data groups, weak split
validation, and misleading unsupported CLI behavior.

Milestone 1 did not pass full acceptance after those findings. This package records
failures and successful corrections without changing the research scope.

## 2. Corrections Implemented

| Finding | Correction |
|---|---|
| Saturation at 0 or max velocity | Piecewise RK4 velocity boundaries |
| Corner-only collision | Separating Axis Theorem for convex rectangles |
| Swept heading interpolation | Shortest wrapped heading interpolation |
| Actuator error overwritten | Separate target, actual steering, feedback, and instant/lagged response |
| Ground-truth controller | Minimal GNSS/odometry/IMU observation estimator |
| Timestamp ambiguity | Command, application, measurement, estimated, and physical timestamps separated |
| Limited scenarios | Five deterministic scenario families |
| Mixed export | Truth, observations, operational commands, estimated state, and metadata separated |
| Three-way split check | Pairwise partition checks against generated episode IDs |
| Unsupported commands | Exit status 2 and no success-shaped experimental output |

## 3. Source Files and Functions Changed

- [`ackermann.py`](/Users/user_1/pact/src/secure_robot_navigation/simulation/ackermann.py):
  `VehicleParams`, `bounded_control`, `apply_actuator`, `bicycle_rhs`, `rk4_step`
- [`collision.py`](/Users/user_1/pact/src/secure_robot_navigation/simulation/collision.py):
  `polygons_intersect`, `footprint_collision`, `minimum_obstacle_clearance`,
  `swept_collision`
- [`tracking.py`](/Users/user_1/pact/src/secure_robot_navigation/simulation/tracking.py):
  route progress, forward target, target distance, goal-speed reduction
- [`nominal.py`](/Users/user_1/pact/src/secure_robot_navigation/estimation/nominal.py):
  `NominalObservationEstimator`
- [`runner.py`](/Users/user_1/pact/src/secure_robot_navigation/simulation/runner.py):
  sensor sampling, estimator loop, termination, metrics, grouped export
- [`scenario.py`](/Users/user_1/pact/src/secure_robot_navigation/simulation/scenario.py):
  `straight_scenario`, `curved_scenario`, `intersection_scenario`,
  `corridor_scenario`, `obstacle_scenario`
- [`cli.py`](/Users/user_1/pact/src/secure_robot_navigation/cli.py):
  sensor-config loading, generated datasets, split validation, unsupported status
- [`vehicle.yaml`](/Users/user_1/pact/configs/vehicle.yaml): actuator time constant

## 4. Mathematical Justification

### Velocity saturation

Within a fixed integration interval, acceleration is piecewise linear:

`v(t)=v0+a*t` at unsaturated regions. The timestep stops at
`t=(vmax-v0)/a` or `t=v0/(-a)`, then remaining time is integrated at the
appropriate velocity boundary (`0` or `vmax`). This prevents negative or
oversaturated velocity and avoids displacement beyond the braking/acceleration
boundary.

### Rear-axle reference and bicycle model

The documented position is the rear axle. The vehicle footprint is centered at
`(x,y)`, with length along its heading and width perpendicular to heading:

`xw=x+c*x_local-s*y_local`, `yw=y+s*x_local+c*y_local`.

Minimum radius remains `Rmin=L/tan(delta_max)`.

### Collision

Convex vehicle and obstacle rectangles are tested by projecting both polygons onto
all rectangle edge normals. If any projection is separating, polygons do not
intersect. This detects containment, edge contact, and complete enclosure.

Swept collision samples translation and shortest heading delta
`wrap(current.psi-previous.psi)`. It remains sampled rather than continuous and
cannot mathematically prove collision-free motion between samples.

### Actuator

`delta_dot=(delta_cmd-delta_actual)/tau`. For `tau=0`, steering response is
instantaneous after bounded steering-rate limiting. The nominal vehicle uses
`tau=0.10 s`.

### Pure pursuit

The controller advances monotonic route progress, selects a forward lookahead
waypoint, uses target distance in the curvature term, and reduces desired speed
with goal distance and braking feasibility. The implementation remains nominal
bring-up tracking, not MPC or Hybrid A*.

## 5. Regression Tests

Test areas include:

- Straight-line and constant-curvature analytical dynamics
- Stationary state
- Braking through zero
- Acceleration through maximum speed
- Finite and positive vehicle parameters
- Actuator lag and instant response
- Actuator configuration loading
- Obstacle contained in vehicle
- Vehicle contained in obstacle
- Boundary and sweep collision
- Seeded scenario family distinction
- Reproducible nominal episode
- GNSS/IMU configuration and sensor reproducibility

Actual test count: **22 passed**.

Selected defect coverage:

| Defect | Test |
|---|---|
| Braking to negative velocity | `test_braking_through_zero_does_not_go_negative` |
| Max-velocity overshoot | `test_acceleration_through_maximum_respects_saturation` |
| Instant actuator response | `test_actuator_tau_zero_is_instantaneous_with_rate_limit` |
| First-order actuator | `test_actuator_first_order_response` |
| Complete containment | `test_obstacle_completely_inside_footprint` |
| Vehicle inside obstacle | `test_vehicle_completely_inside_obstacle` |
| Boundary collision | `test_boundary_collision` |
| Actuator config | `test_vehicle_actuator_tau_loaded` |

## 6. Actual Test and Lint Results

Pytest:

```text
......................                                 [100%]
22 tests passed
```

Ruff:

```text
All checks passed!
```

Coverage: **70% overall**. Implemented simulation core:

- `ackermann.py`: 92%
- `nominal.py`: 100%
- `collision.py`: 77%
- `environment.py`: 84%
- `runner.py`: 97%
- `tracking.py`: 94%

The 85% engineering goal is not yet reached. 70% was not substituted for
behavioral correctness.

## 7. Scenario Validation Results

Ten independent instances were run for each of five families.

| Family | Success | Collision | Timeout | Mean tracking RMSE (m) | Mean bounded clearance (m) |
|---|---:|---:|---:|---:|---:|
| Straight | 90% | 0% | 10% | 0.718 | N/A, no obstacles |
| Curved | 30% | 0% | 70% | 3.489 | N/A, no obstacles |
| Intersection | 0% | 0% | 100% | 3.110 | 0.449 |
| Corridor | 100% | 0% | 0% | 0.389 | 1.127 |
| Static obstacle | 0% | 0% | 100% | 1.681 | 0.280 |

No failed run was discarded. The straight, curved, and static results demonstrate
that the nominal pure-pursuit bring-up controller is not a final general planner.
No success threshold was modified after observing results.

Representative seed-42 output:

- Goal reached: true
- Collision: false
- Duration: 8.75 s
- 175 steps
- Final distance: 0.1757896933636198 m
- Distance traveled: 8.211794490594198 m
- Maximum velocity: 1.0 m/s

## 8. Representative Trajectory Plots

[`nominal_trajectory.png`](/Users/user_1/pact/results/nominal_trajectory.png)
includes the trajectory, start/end, reference waypoints, goal, and obstacle
geometry in obstacle scenarios.

## 9. Ground-Truth Isolation Verification

The operational controller receives `NominalObservationEstimator` state derived from
GNSS, odometry, and IMU observations. The runner no longer initializes estimator
state from simulator truth.

Grouped outputs:

- `*.csv`/`*.parquet`: physical truth
- `*.observations.csv`: observed clean sensor data
- `*.operational.csv`: estimated state and command separation
- `*_manifest.json`: scenario, seed, configuration, and evaluation metadata

There is no truth channel in the nominal observation estimator or operational
controller input.

## 10. Remaining Limitations

- 85% coverage is a target rather than a reached result.
- Swept collision remains sampled.
- Satellite/IMU/odometry observation integration is nominal and no formal EKF exists.
- Curved, intersection, and obstacle waypoint selection does not guarantee success.
- No dynamic obstacles.
- No attack injection or dataset labels.
- Collision clearance at no-obstacle states is `inf`, meaning unavailable rather than
  a measured infinite clearance.
- `train`, `evaluate`, and `benchmark` remain explicit unsupported status.

## 11. Requirements Traceability

| M1 requirement | Implementation | Status |
|---|---|---|
| Bounded bicycle integration | `ackermann.py`, `rk4_step` | Implemented |
| Saturation boundary handling | `rk4_step` | Corrected |
| Complete footprint collision | `collision.py`, SAT | Implemented |
| Swept collision | `collision.py`, `swept_collision` | Implemented/sampled |
| Actuator lag | `apply_actuator` | Implemented |
| Pure-pursuit bring-up | `tracking.py` | Implemented; not final MPC |
| Sensors | runner and sensor modules | Integrated nominally |
| Observation estimator | `estimation/nominal.py` | Implemented |
| Scenario families | `scenario.py` | Implemented |
| Dataset separation | runner exports | Implemented |
| Episode split pairwise validation | `cli.py`, split manifest | Implemented |
| Metrics | `EpisodeResult`, runner | Implemented |
| M2 attack/dataset | Not in scope | Deferred |

## 12. Reproducibility

Environment:

- Python 3.12.2
- macOS Darwin 25.4.0 x86_64
- NumPy 1.26.4
- SciPy 1.13.1
- pandas 2.1.3
- PyArrow 22.0.0
- Matplotlib 3.8.2
- pytest 8.4.2
- pytest-cov 7.1.0
- Ruff 0.17.6

Commands:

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

## 13. Milestone 2 Readiness Assessment

Milestone 1B is not ready for independent approval until a reviewer accepts the
corrective implementation and the transparent scenario failures. It is more suitable
as a controlled nominal foundation than the previous package, but it should not
proceed to attack simulation until this review is independently signed off.

Milestone 2 remains deferred.
