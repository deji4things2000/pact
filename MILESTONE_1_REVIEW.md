# MILESTONE 1 REVIEW

**Review date:** 2026-11-26  
**Repository:** `/Users/user_1/pact`  
**Scope:** Milestone 1 only; Milestone 2 and later milestones not implemented.

## 1. Executive Summary

### Milestone objectives

PROJECT_SPECIFICATION.md Milestone 1 requires an executable nominal Ackermann bicycle
simulation, bounded fixed-step dynamics, footprint collision detection, LiDAR raycasting,
sensor models, nominal bring-up tracking, seeded maps/scenarios, replayable episode
logging, and CSV/Parquet/plot outputs.

### Completed functionality

- Python 3.12 `src` package with editable installation.
- Ackermann kinematic bicycle dynamics integrated by fixed-step RK4.
- Steering, steering-rate, acceleration, braking, and forward-speed bounds.
- Angle wrapping and stationary-state behavior.
- Swept rectangular-footprint collision detection.
- 2D raycast against rectangular obstacles and map boundaries.
- GNSS, IMU, odometry, actuator-feedback, and LiDAR observation interfaces.
- Seeded straight and randomized obstacle-map scenario helpers.
- Simple pure-pursuit bring-up controller explicitly labeled as not final MPC.
- Deterministic episode runner with CSV and Parquet export.
- CLI smoke commands, split manifest, and Matplotlib trajectory plot.
- 11 automated tests, Ruff CI-style lint, VS Code configuration, and GitHub Actions CI.
- Seed-42 output reached the configured goal.

### Outstanding functionality

- Representative curved routes, intersections, corridors, and dynamic obstacles are not
  all implemented and not exercised.
- Independent sensor sample rates, dropout, stale samples, missingness masks, biases,
  and synchronized causal alignment are not integrated into the episode runner.
- The full observation schema and truth/observation/label separation described for
  Milestone 2 are absent.
- Full seeded map generation, multi-map dataset export, and controller sensor-only
  integration are incomplete.
- The nominal export is not an attack dataset and must not be treated as such.
- Test coverage does not cover every sensor model or CLI command.

### Deviations from PROJECT_SPECIFICATION.md

1. Shapely is not installed or used. Collision and geometry use local rectangle and
   segment implementations; this is a valid initial CPU-only implementation.
2. The pure-pursuit controller is present only as bring-up code, as required.
3. `straight_scenario()` was changed to an empty `Map2D` because the initial corridor
   helper blocked the nominal route with a wall-like obstacle. It remains separate
   from randomized obstacle scenarios.
4. The actuator first-order lag is implemented in `rk4_step` call flow? No:
   `bounded_control` and optional `actuator_tau_s` logic exist in the runner, but the
   vehicle configuration does not define `actuator_tau_s`, and `load_vehicle()` does
   not map that field. The nominal run therefore uses `tau=0`.
5. The CLI futures for `train`, `evaluate`, and `benchmark` are explicit scaffolds,
   not claimed experimental implementations.
6. The review found no formal M1 success threshold; the implementation reports the
   observed seed-42 result rather than inventing a threshold.

## 2. Repository Structure

```text
.
├── .github/
│   ├── copilot-instructions.md
│   └── workflows/ci.yml
├── .vscode/
│   ├── extensions.json
│   ├── launch.json
│   ├── settings.json
│   └── tasks.json
├── configs/
│   ├── attacks.yaml
│   ├── experiment.yaml
│   ├── planning.yaml
│   ├── sensors.yaml
│   ├── training.yaml
│   └── vehicle.yaml
├── data/
│   └── splits/split_manifest.json
├── docs/
│   ├── architecture.md
│   ├── decisions.md
│   ├── progress.md
│   ├── experiment_protocol.md
│   └── data_dictionary.md
├── notebooks/
├── paper/
├── results/
│   ├── generation_manifest.json
│   ├── nominal_seed_42.csv
│   ├── nominal_seed_42.parquet
│   ├── nominal_seed_42_manifest.json
│   └── nominal_trajectory.png
├── ros2_ws/
│   └── src/secure_navigation_ros/
│       ├── secure_navigation_ros/
│       ├── launch/
│       ├── config/
│       ├── worlds/
│       └── models/
├── scripts/
├── src/secure_robot_navigation/
│   ├── __init__.py
│   ├── __main__.py
│   ├── cli.py
│   ├── config.py
│   ├── cybersecurity/
│   ├── data/
│   ├── estimation/
│   ├── evaluation/
│   ├── experiments/
│   ├── models/
│   ├── physics/
│   ├── planning/
│   ├── safety/
│   └── simulation/
│       ├── ackermann.py
│       ├── collision.py
│       ├── environment.py
│       ├── obstacles.py
│       ├── runner.py
│       ├── scenario.py
│       ├── tracking.py
│       └── sensors/
├── tests/
│   ├── unit/
│   └── integration/
├── .gitignore
├── PROJECT_SPECIFICATION.md
├── README.md
├── MILESTONE_1_REVIEW.md
└── pyproject.toml
```

### Module status

| Area | Status | Purpose |
|---|---|---|
| `simulation/ackermann.py` | Implemented | State/control types, limits, bicycle RHS, RK4 |
| `simulation/collision.py` | Implemented | Footprint and swept collision |
| `simulation/environment.py` | Implemented | Rectangles, boundaries, segment intersection, LiDAR raycast |
| `simulation/scenario.py` | Partial | Straight route and seeded randomized map helpers |
| `simulation/runner.py` | Implemented for nominal smoke | Episode loop, termination, CSV/Parquet export |
| `simulation/tracking.py` | Implemented as bring-up | Pure-pursuit nominal tracking |
| `simulation/obstacles.py` | Implemented helper | Rectangle construction |
| GNSS/IMU/odometry LiDAR sensors | Partial | Independent classes, not integrated with the episode runner |
| `cybersecurity`, `data`, `models`, `estimation`, `planning`, `safety`, `experiments`, `evaluation` | Unimplemented or namespace-only | Future milestone scaffold |
| `cli.py` | Partial | Implemented simulate/generate/split/plot; future commands are explicit scaffolds |
| ROS 2 workspace | Unimplemented scaffold | Acceptance not reached |

## 3. Software Environment

- Python: 3.12.2
- OS: Darwin 25.4.0, architecture x86_64
- Package version: `secure-robot-navigation 0.1.0`

Core dependencies:

| Package | Version |
|---|---|
| numpy | 1.26.4 |
| scipy | 1.13.1 |
| pandas | 2.1.3 |
| pyarrow | 22.0.0 |
| matplotlib | 3.8.2 |
| PyYAML | 6.0.1 |
| pytest | 8.4.2 |
| pytest-cov | 7.1.0 |
| Ruff | 0.17.6 |

Installation:

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
python -m pip install -e '.[dev]'
```

Execution:

```bash
python -m pytest -q
ruff check src tests
python -m secure_robot_navigation.cli --help
python -m secure_robot_navigation.cli simulate --config configs/experiment.yaml --seed 42
python -m secure_robot_navigation.cli generate --config configs/experiment.yaml --episodes 20
python -m secure_robot_navigation.cli split --config configs/experiment.yaml
python -m secure_robot_navigation.cli plot --config configs/experiment.yaml
```

## 4. System Architecture

```mermaid
flowchart TD
  C[YAML configuration] --> R[Episode runner]
  S[Scenario and Map2D] --> R
  R --> P[Pure-pursuit bring-up controller]
  P --> B[Bounded control]
  B --> D[RK4 bicycle dynamics]
  D --> G[Ground-truth State]
  G --> CO[Collision and swept-footprint checks]
  G --> SN[Sensor model interfaces]
  SN --> O[Observed/copy-oriented values]
  G --> L[Episode truth export]
  O --> L2[Not yet integrated into runner export]
  R --> CSV[CSV trajectory]
  R --> PQ[Parquet trajectory]
  R --> MAN[Episode manifest]
  CSV --> PLT[Trajectory plot]
```

The runner selects an intended command from pure pursuit, applies steering and
acceleration limits, integrates one step, and performs collision checks. Sensor
interfaces exist but are not called by `run_episode()`. Thus operational observations
are not currently a separate causal data stream in the episode export.

## 5. Mathematical Implementation

### Ackermann kinematic bicycle

For state \(x=[x,y,\psi,v]\) and control \(u=[a,\delta]\):

\[
\dot{x}=v\cos\psi,\quad \dot{y}=v\sin\psi,\quad
\dot{\psi}=v/L\tan\delta,\quad \dot{v}=a
\]

Source: [`bicycle_rhs()`](/Users/user_1/pact/src/secure_robot_navigation/simulation/ackermann.py:74)
and [`State/Control`](/Users/user_1/pact/src/secure_robot_navigation/simulation/ackermann.py:10).

The implementation forces \(v\ge0\) in the RK4 step, which is stronger than a general
forward/backward bicycle model and is consistent with initial forward-only scope.

### RK4 integration

\[
k_1=f(t,x,u),\quad k_2=f(x+h k_1/2,u),\ldots,\quad
x_{n+1}=x_n+h(k_1+2k_2+2k_3+k_4)/6
\]

Source: [`rk4_step()`](/Users/user_1/pact/src/secure_robot_navigation/simulation/ackermann.py:85).
`dt_s=0.05 s`. Heading is wrapped after integration.

### Constraints

- \(a\in[-a_{\rm brake,max},a_{\rm max}]\)
- \(v\in[0,v_{\rm max}]\)
- \(\delta\in[-\delta_{\rm max},\delta_{\rm max}]\)
- \(|\delta_n-\delta_{n-1}|\le\dot\delta_{\rm max}\Delta t\)

Source: [`bounded_control()`](/Users/user_1/pact/src/secure_robot_navigation/simulation/ackermann.py:61)
and [`rk4_step()`](/Users/user_1/pact/src/secure_robot_navigation/simulation/ackermann.py:85).

### Pure pursuit

The controller selects a waypoint by lookahead and computes:

\[
\delta=\operatorname{clip}\left(
\operatorname{atan2}(2L y_{\rm local},d_{\rm lookahead}^2),
-\delta_{\max},\delta_{\max}\right)
\]

and \(a=\operatorname{clip}(K_v(v_{\rm desired}-v),-2,1)\), where
\(v_{\rm desired}=v_{\rm max}\min(0.35d,1)\).

Source: [`pure_pursuit_control()`](/Users/user_1/pact/src/secure_robot_navigation/simulation/tracking.py:6).
This is nominal bring-up control, not final MPC.

### Footprint and collision

The rectangle is transformed from local corners using:

\[
x_w=x+c_x\cos\psi-y_{\rm local}\sin\psi,\quad
y_w=y+c_x\sin\psi+y_{\rm local}\cos\psi
\]

Source: [`footprint_corners()`](/Users/user_1/pact/src/secure_robot_navigation/simulation/collision.py:7).
A swept segment interpolates the entire footprint between states and samples at
`spacing_m=0.05` by default. Source: [`swept_collision()`](/Users/user_1/pact/src/secure_robot_navigation/simulation/collision.py:31).

### Sensor observations

- GNSS: \(z_x=x+\epsilon_x,z_y=y+\epsilon_y,\epsilon_i\sim N(0,\sigma^2)\).
- IMU yaw rate: \(z_{\dot\psi}=\dot\psi+\epsilon\).
- IMU acceleration: \(z_a=a+\epsilon\).
- Odometry: \(z_v=v+\epsilon,\epsilon\sim N(0,\sigma^2)\).

Sources: [GNSS](/Users/user_1/pact/src/secure_robot_navigation/simulation/sensors/gnss.py:12),
[IMU](/Users/user_1/pact/src/secure_robot_navigation/simulation/sensors/imu.py:13),
[odometry](/Users/user_1/pact/src/secure_robot_navigation/simulation/sensors/odometry.py:12).
No bias, dropout, stale, timestamp-age, or missingness behavior is integrated.

### LiDAR

For ray heading \(\psi+2\pi i/N\), raycast intersects line segments and returns the
closest positive intersection distance, capped at `max_range_m`.

Source: [`raycast()`](/Users/user_1/pact/src/secure_robot_navigation/simulation/environment.py:56)
and [`sample_lidar()`](/Users/user_1/pact/src/secure_robot_navigation/simulation/sensors/lidar.py:9).
The implementation has 36 rays by default and Gaussian range noise in the sample
interface, with 0.02 m fixed standard deviation.

## 6. Configuration Parameters

### Vehicle

| Parameter | Value | Unit | Justification | Location |
|---|---:|---|---|---|
| wheelbase | 0.26 | m | Example from specification | `configs/vehicle.yaml` |
| dt | 0.05 | s | 20 Hz fixed step | `vehicle.yaml`, `experiment.yaml` |
| steering max | 0.5235987756 | rad (30 deg) | Spec example | `vehicle.yaml` |
| steering rate max | 1.0 | rad/s | Example implementation limit | `vehicle.yaml` |
| speed max | 1.0 | m/s | Spec example | `vehicle.yaml` |
| acceleration max | 1.0 | m/s² | Spec example | `vehicle.yaml` |
| braking max | 2.0 | m/s² | Spec example | `vehicle.yaml` |
| vehicle length | 0.42 | m | Synthetic footprint | `vehicle.yaml` |
| vehicle width | 0.30 | m | Synthetic footprint | `vehicle.yaml` |

### Sensors

| Parameter | Value | Unit | Location |
|---|---:|---|---|
| GNSS rate | 10 | Hz | `configs/sensors.yaml` |
| GNSS noise | 0.03 | m std dev | `configs/sensors.yaml` |
| IMU rate | 20 | Hz | `configs/sensors.yaml` |
| yaw-rate noise | 0.01 | rad/s std dev | `configs/sensors.yaml` |
| acceleration noise | 0.05 | m/s² std dev | `configs/sensors.yaml` |
| odometry rate | 20 | Hz | `configs/sensors.yaml` |
| wheel-speed noise | 0.02 | m/s std dev | `configs/sensors.yaml` |
| LiDAR rate | 10 | Hz | `configs/sensors.yaml` |
| LiDAR rays | 36 | count | `configs/sensors.yaml` |
| LiDAR max range | 8.0 | m | `configs/sensors.yaml` |

### Simulation/controller

| Parameter | Value | Unit | Location |
|---|---:|---|---|
| seed | 42 | integer | `configs/experiment.yaml` |
| episodes | 20 | count | `configs/experiment.yaml` |
| episode duration | 20.0 | s | `configs/experiment.yaml` |
| goal tolerance | 0.20 | m | `configs/experiment.yaml` |
| pure-pursuit lookahead | 0.8 | m | Default in `tracking.py` |
| pure-pursuit speed gain | 1.5 | 1/s | `tracking.py` |
| sweep spacing | 0.05 | m | Default in `collision.py` |
| map bounds | ±20 | m | `Map2D` defaults |

## 7. Dataset and Logging

### Nominal trajectory data dictionary

| Field | Unit | Source |
|---|---|---|
| episode_id | integer/seed string in manifest | runner |
| map_id | string | scenario |
| seed | integer | CLI |
| timestamp_s | s | loop |
| dt_s | s | vehicle parameter |
| x_m | m | truth state |
| y_m | m | truth state |
| psi_rad | rad | truth heading |
| speed_m_s | m/s | truth speed |
| intended_* | units in name | pure-pursuit output |
| applied_* | units in name | bounded control |

Example seed-42 rows:

| timestamp_s | x_m | y_m | psi_rad | speed_m_s | applied_steering_rad |
|---:|---:|---:|---:|---:|---:|
| 0.0 | 0.00065625 | 0 | 0 | 0.02625 | 0 |
| 12.65 | 7.80692708 | 0 | 0 | 0.99970540 | 0 |

CSV and Parquet schemas are inferred by pandas/PyArrow. No formal versioned
Milestone 2 schema is implemented. CSV and Parquet contain the same nominal truth and
command fields, with the episode manifest stored separately.

Episode partitioning: the CLI split shuffles 20 IDs using seed 42 and allocates
70%/15%/15% train/val/test. The manifest reports `episode_disjoint: true`, but it is
only an ID manifest; no episode windows or real attack data exist.

Randomness: seed 42 is passed to scenario generation and episode output. The straight
scenario is independent of random seed. Sensor sample classes accept NumPy generators.
No global random state is used in the nominal loop.

Ground-truth separation: exported rows mix truth state and actual/applied commands
with intended commands. There is no separate clean observation, attacked observation,
truth, label, or metadata dataset yet.

Potential leakage: none in the present nominal split because no model training occurs.
Milestone 2 must enforce split-before-windowing, training-only imputation/scaling,
and feature allowlists.

## 8. Testing and Verification

### Automated tests

| Test | Verification |
|---|---|
| `test_straight_line_analytical` | Constant control produces 0.1 m forward motion at v=1, dt=0.1 |
| `test_constant_curvature` | RK4 heading change matches L, speed, steering analytical result |
| `test_stationary_state` | Zero speed/control leaves x/y/psi/v unchanged within precision |
| `test_control_limits_and_steering_rate` | Accel/steering bounds and rate bound |
| `test_raycast_perpendicular_wall` | +x ray intersects wall at 5 m |
| `test_raycast_miss` | Ray misses obstacle and reaches max range |
| `test_goal_and_obstacle_separate` | Footprint collision/noncollision for map objects |
| `test_sweep_detects_fast_corner_crossing` | Swept collision detects crossing |
| `test_sensor_sampling_is_reproducible` | GNSS seeded NumPy reproducibility |
| `test_sensor_rates_are_configuration_data` | Sensor config rate fields |
| `test_reproducible_nominal_episode` | Same seed and data; CSV/Parquet files exist |

Actual pytest result:

```text
...........                                                                  [100%]
11 tests passed
```

Actual Ruff result:

```text
All checks passed!
```

Coverage:

- Overall line coverage: 53%
- `ackermann.py`: 88%
- `collision.py`: 100%
- `environment.py`: 86%
- `tracking.py`: 95%
- `runner.py`: 87%
- `scenario.py`: 58%
- CLI/config/sensor modules have zero or partial unit coverage.

Important untested behavior:
- End-to-end sensor alignment and runner integration.
- GNSS, IMU, odometry, actuator, and LiDAR no-attack data in the episode.
- Curved routes and intersections.
- Dynamic obstacles.
- Independent seed variation in automated tests.
- Goal, timeout, and collision termination together across maps.
- Steering actuator `tau` in runnable configuration.
- Export manifest hashing and reproducible environment metadata.
- Negative CLI invalid-input and exit-code behavior.

## 9. Nominal Simulation Results

Seed-42 result:

| Item | Actual |
|---|---|
| Starting position | `(0, 0) m` |
| Starting heading | `0 rad` |
| Starting speed | `0 m/s` |
| Goal position | `(8, 0) m` |
| Environment | `Map2D` default bounds, no obstacles |
| Map ID | `straight_corridor` |
| Controller | Pure pursuit, nominal bring-up |
| Duration | 12.7 s nominal run time, 254 steps |
| Maximum configured duration | 20 s |
| Distance traveled | 7.806270832382913 m |
| Final position | `(7.806927082382913, 0) m` |
| Final distance to goal | 0.193072917617087 m |
| Collision | false |
| Goal reached | true |
| Timeout | false |
| Minimum obstacle clearance | N/A: no obstacles configured |
| Maximum steering angle | 0 rad / 0 deg |
| Maximum velocity | 0.9997054008164992 m/s |
| Maximum acceleration | 0.5508072125292636 m/s² |
| Minimum acceleration | -0.2969143803610217 m/s² |
| Lateral tracking error | 0 m for the x-axis reference y=0; formal path metric unavailable |

Artifacts:

- [`nominal_seed_42.csv`](/Users/user_1/pact/results/nominal_seed_42.csv)
- [`nominal_seed_42.parquet`](/Users/user_1/pact/results/nominal_seed_42.parquet)
- [`nominal_trajectory.png`](/Users/user_1/pact/results/nominal_trajectory.png)
- [`nominal_seed_42_manifest.json`](/Users/user_1/pact/results/nominal_seed_42_manifest.json)

## 10. Robustness Verification

Twenty nominal simulations used independent seeds 40 through 59. All used the same
straight scenario and configuration:

- Success: 20/20
- Collision: 0/20
- Timeout: 0/20
- Each result: 254 steps, final distance 0.193072917617087 m

This result is not evidence of general navigation robustness because the seeds do not
affect the straight route.

Additional supported custom configurations:

| Case | Success | Collision | Timeout | Steps | Final distance |
|---|---|---|---:|---:|---:|
| Alternate start `(-2,-2)`, alternate goal `(6,2)` | false | false | true | 400 | 5.995873 m |
| Obstacle route | false | false | true | 400 | 6.361673 m |

Limitations:
- The custom-route timeout is an implementation limitation of the bring-up controller.
- No obstacles were reached; no collision occurred in the alternate case.
- No formal confidence interval or navigation success threshold was estimated.
- No steering curves, curved analytical tests, route diversity, actuator mismatch,
  or sensor dropout was tested.

## 11. Technical Decisions and Limitations

### Technical decisions

- Fixed-step RK4 with SI units and radians.
- Kinematic bicycle instead of dynamic vehicle model.
- Forward-only scope; negative final speed is prohibited.
- Pure pursuit is explicitly a bring-up controller.
- Rectangle footprint and sweep at 0.05 m.
- No Shapely dependency for initial CPU-only geometry.
- Pytest pinned `<9` due to the available pytest-asyncio incompatibility with pytest 9.

### Known bugs and limitations

- Randomized `seeded_map()` is not used by `straight_scenario()`.
- The nominal runner does not consume the implemented sensor models.
- The nominal export does not yet implement the documented Milestone 2 schema.
- Sensor configuration rates are not enforced as independent sample rates.
- CLI `generate` only writes episode summaries, not 20 separate trajectory files.
- `episode_id` in the CSV is numeric seed and is not a formal unique episode ID.
- Custom alternating waypoints can make pure pursuit timeout.
- First-order actuator lag has code in the runner but no effective vehicle-config mapping.
- No formal map-validation unit tests, map reachability check, or route feasibility check.

### Numerical risks

- RK4 is explicit and may require smaller `dt` for different parameters.
- RK4 is applied to heading and later wrapped, which is acceptable for the tested range
  but no large-curvature stress test exists.
- Swept collision sampling can miss narrow obstacles when translation plus rotation
  exceeds 0.05 m. Rotation interpolation is linear and may not exactly represent a
  curved swept footprint.
- Raycast uses epsilon denominators and direct segment parameters; it is not a
  production-quality robust geometry library.
- Pure-pursuit lookahead and gain are not dynamically selected.

## 12. Requirements Traceability

| Milestone 1 requirement | Implementation | Test / verification | Status |
|---|---|---|---|
| Bicycle state/control and units | `ackermann.py:10,18,74` | analytical tests | Complete |
| Fixed-step RK4 | `ackermann.py:85` | straight/curvature tests | Complete |
| Steering/rate/speed/accel/braking limits | `ackermann.py:61,24` | control-limit test | Complete |
| Angle wrapping | `ackermann.py:5` | stationary/curvature | Partial/complete for helper |
| Minimum turn radius | `VehicleParams.minimum_turn_radius_m` | Not directly tested | Partial |
| Rectangular footprint | `collision.py:7` | collision tests | Complete |
| Swept collision | `collision.py:31` | sweep test | Complete |
| Seeded maps/routes | `scenario.py:17,32` | no automated robustness test | Partial |
| Nominal tracking | `tracking.py:6` | nominal episode | Partial bring-up |
| Termination by goal/timeout/collision | `runner.py:32` | episode integration | Partial |
| GNSS, IMU, odometry | sensor modules | reproducibility/config tests | Partial |
| LiDAR raycast | `environment.py:56`, `lidar.py:9` | two raycast tests | Partial |
| Independent sample rates/dropout/stale/masks | sensor configs only | None | Unimplemented |
| Truth/observed separation | separate sensor interfaces conceptually | None | Partial |
| CSV/Parquet export | `runner.py:32` | integration test | Complete |
| Visual trajectory | `cli.py:112` | actual PNG created | Complete |
| Reproducible seed | scenario/runner/CLI | integration test | Complete |
| Nominal representative navigation | straight scenario | seed 42 and 20 seeds | Partial |

## 13. Milestone 2 Readiness

The implementation is not ready for complete controlled cyberattack simulation and
dataset generation because the attack, data schema, windowing, train/validation/test
split-before-windowing, and feature-pipeline milestones are absent.

Before Milestone 2:
- Integrate sensor classes into the episode runner.
- Implement a canonical observation/truth/labels schema.
- Add attack injection on copied messages only.
- Separate intended command, applied actuator command, and clean/observed telemetry.
- Implement independent sensor timestamps and valid/missing masks.
- Add a formal episode partition manifest before window construction.
- Define feature allowlist and leakage tests.
- Implement sensor replay correctly without exposing truth or labels.
- Extend scenario coverage beyond the straight route.

## 14. Reproducibility

Git commit: `77bf1d613b937c273d77e808ced16207d7bb467f`

Working tree status at review capture: the implementation is clean at the base commit;
review documents, logs, and generated archive are review artifacts. Exact archive
contents are self-contained and exclude the Git directory.

Exact commands:

```bash
cd /Users/user_1/pact
python -m pip install -e '.[dev]'
python -m pytest -q
ruff check src tests
python -m pytest --cov=secure_robot_navigation --cov-report=term-missing -q
python -m secure_robot_navigation.cli simulate --config configs/experiment.yaml --seed 42
python -m secure_robot_navigation.cli generate --config configs/experiment.yaml --episodes 20
python -m secure_robot_navigation.cli split --config configs/experiment.yaml
python -m secure_robot_navigation.cli plot --config configs/experiment.yaml
```
