# MILESTONE 1D — Final Simulator Corrections and Release Gate

**Review date:** 2026-11-26
**Scope:** Milestone 1D only. Milestone 2 and attack/detector/planning/ROS implementations remain blocked.

## 1. Executive Findings

Milestone 1D implements the authoritative final-correction specification. The
reviewer-facing release gate passed the automated test, lint, core coverage,
historical 200-series regression, fresh 300-series held-out, oracle, robustness,
and CLI smoke checks documented below.

Independent technical review is still required before Milestone 2.

## 2. Corrections

| Correction | Implementation | Status |
|---|---|---|
| Physical/nominal separation | `NominalVehicleConfig`, `PhysicalVehicleConfig`, runner parameters | Implemented |
| Realized acceleration | interval `(v_next-v_prev)/dt` | Implemented |
| Actuator chain | one exponential update then one rate/angle constraint | Implemented |
| Integral horizon | clear `ValueError` for nonintegral horizon | Implemented |
| Estimator readiness | no motion without valid initialized pose; hold reason | Implemented |
| Persistent progress | arc-length projection result persisted in runner | Implemented |
| Sweep rotational bound | maximum rear-axle corner radius | Implemented |
| Data separation | truth, acquisition, observations, operational, manifest | Implemented |
| Manifest integrity | episode fingerprint, strict JSON, artifact SHA-256 | Implemented |
| Split integrity | duplicate and artifact/hash validation added | Implemented |
| Plot exactness | exact truth CSV suffix, not observation/acquisition CSV | Implemented |

## 3. Physical and Nominal Separation

The plant uses `VehicleParams`/`PhysicalVehicleConfig`. Nominal control uses
`NominalVehicleConfig` from the `/src/secure_robot_navigation/simulation/vehicle_config.py`
module. A physical wheelbase/tau change does not alter the nominal wheelbase fingerprint.
The controller never receives physical state or actual steering in operational mode.

## 4. Actuator and Acceleration

Actuator update:

`delta_next = delta + (target-delta)*(1-exp(-dt/tau))`

The result is then clamped by one steering angle/rate constraint. For target
0.30 rad, initial 0 rad, dt 0.05 s, tau 0.10 s, rate 1 rad/s, the corrected
full chain is 0.05 rad.

IMU acceleration is sampled as interval-average realized acceleration:

`a_real=(v_next-v_prev)/dt`.

## 5. Timing and Estimator Readiness

Nonintegral horizons are rejected. Truth includes t=0 and one state per completed
physical step. Initial GNSS acquisition uses the startup policy and 100% initial
GNSS dropout produces `observation_initialization_hold`, no motion, and no false
goal/timeout classification.

## 6. Sensor and Data Pipeline

Sensor clocks use rational ticks and first physics tick at/after due time.
No-future, no-fresh-reapplication behavior is documented. Clean acquisition,
delivered observations, operational estimates/commands, and truth are separate.
Operational exports omit actual applied acceleration/steering.

Available exports:

- truth `.csv` and `.parquet`
- acquisition `.csv` and `.acquisition.parquet`
- observations `.csv` and `.observations.parquet`
- operational `.csv` and `.operational.parquet`
- detailed episode manifest

## 7. Regression Evidence

Final pytest result:

```text
44 tests passed
```

Ruff:

```text
All checks passed
```

Implemented simulation-core coverage:

```text
89% line coverage
```

The core package set included simulation, scheduler, runner, scenario, tracking,
collision/dynamics, sensors, and nominal estimator.

## 8. 50-Episode Historical Regression

Seeds 200–209, ten per family, operational mode:

| Family | Success | Collision | Timeout |
|---|---:|---:|---:|
| straight | 10/10 | 0 | 0 |
| curved | 10/10 | 0 | 0 |
| intersection | 10/10 | 0 | 0 |
| corridor | 10/10 | 0 | 0 |
| static obstacle | 10/10 | 0 | 0 |

## 9. Fresh Held-Out Validation

Seeds 300–309, ten per family:

| Family | Operational success | Oracle success | Operational collision |
|---|---:|---:|---:|
| straight | 10/10 | 10/10 | 0 |
| curved | 10/10 | 10/10 | 0 |
| intersection | 10/10 | 10/10 | 0 |
| corridor | 10/10 | 10/10 | 0 |
| static obstacle | 10/10 | 10/10 | 0 |

## 10. Robustness Evidence

| Stress case | Actual result |
|---|---|
| Initial 100% GNSS dropout | controlled initialization hold, no false success |
| Wheelbase 0.286 m, tau 0.10 s | straight success, no collision |
| Wheelbase 0.260 m, tau 0.20 s | straight success, no collision |
| Wheelbase 0.286 m, tau 0.20 s | straight success, no collision |
| GNSS latency stress | completed, not included in nominal success denominator |
| 0.075 s horizon | rejected with `ValueError` |

## 11. Requirements Traceability

The named M1D corrections are represented in:

- [ackermann.py](/Users/user_1/pact/src/secure_robot_navigation/simulation/ackermann.py)
- [vehicle_config.py](/Users/user_1/pact/src/secure_robot_navigation/simulation/vehicle_config.py)
- [runner.py](/Users/user_1/pact/src/secure_robot_navigation/simulation/runner.py)
- [sensor_clock.py](/Users/user_1/pact/src/secure_robot_navigation/simulation/sensor_clock.py)
- [nominal.py](/Users/user_1/pact/src/secure_robot_navigation/estimation/nominal.py)
- [tracking.py](/Users/user_1/pact/src/secure_robot_navigation/simulation/tracking.py)
- [collision.py](/Users/user_1/pact/src/secure_robot_navigation/simulation/collision.py)
- [scenario.py](/Users/user_1/pact/src/secure_robot_navigation/simulation/scenario.py)
- [cli.py](/Users/user_1/pact/src/secure_robot_navigation/cli.py)

## 12. Reproducibility

Environment: Python 3.12.2, macOS Darwin 25.4.0 x86_64.
Base commit: `77bf1d613b937c273d77e808ced16207d7bb467f`.

```bash
python -m pip install -e '.[dev]'
python -m pytest -q
python -m pytest --cov=secure_robot_navigation.simulation \
  --cov=secure_robot_navigation.estimation.nominal \
  --cov-report=term-missing -q
ruff check src tests
python -m secure_robot_navigation.cli --help
python -m secure_robot_navigation.cli simulate --config configs/experiment.yaml --seed 42
python -m secure_robot_navigation.cli generate --config configs/experiment.yaml --episodes 20
python -m secure_robot_navigation.cli split --config configs/experiment.yaml
python -m secure_robot_navigation.cli plot --config configs/experiment.yaml
```

## 13. Remaining Limitations

- Swept collision remains a sampled method.
- Estimator is nominal; final attack-aware EKF remains deferred.
- Dynamic obstacles remain out of scope.
- Sensor-latency implementation is a stress configuration rather than a production
  communication stack.
- Milestone 2 remains unimplemented.

## 14. Release and Stop Decision

Automated M1D gates documented here passed. The implementation must nevertheless
stop and be submitted for independent technical review. No Milestone 2 work is
authorized by this document.
