# Milestone 1D — Final acceptance corrections (narrow scope)

## Decision and preserved evidence

Do not implement Milestone 2 until these corrections are reviewed. Freeze the existing nominal tracking, bicycle dynamics, geometry, sensor acquisition, rational scheduling and normal startup recovery. The independent reviewer reran 150 episodes (50 historical operational, 50 fresh operational, 50 matched oracle); all reached the goal with zero recorded collisions/timeouts. All four submitted robustness probes passed. 66/81 tests passed in the independent Python 3.13 environment; 15 were blocked solely by the missing Parquet engine. All 88 archived artifact hashes matched after resolving original paths to the archive. Copilot reports 81 passing tests, 90.25% core coverage, Ruff clean. Do not treat these results as proof of general safety.

## 1. Remove physical-parameter leakage from issued stop commands

In `simulation/runner.py`, the stale-essential branch constructs `intended.acceleration=-min(nominal_config.max_braking_m_s2, params.max_braking_m_s2)`. This is an operational command and is also fed back into the nominal estimator. It reveals the hidden physical braking bound. Physical clamping belongs after nominal command generation.

Independent reproduction (from repository root, using `PYTHONPATH=src`):

```python
from dataclasses import replace
from unittest.mock import patch
from secure_robot_navigation.cli import load_vehicle, load_nominal_vehicle
from secure_robot_navigation.simulation.runner import run_episode
from secure_robot_navigation.simulation.scenario import straight_scenario
from secure_robot_navigation.estimation.nominal import NominalObservationEstimator

physical = load_vehicle('configs/vehicle.yaml')
nominal = load_nominal_vehicle('configs/nominal_vehicle.yaml')
original = NominalObservationEstimator.update
for cap in (0.15, 0.6):
    calls = []
    def spy(self, *args, **kwargs):
        calls.append((kwargs['measurement_time_s'], kwargs['issued_accel_m_s2']))
        return original(self, *args, **kwargs)
    with patch.object(NominalObservationEstimator, 'update', spy):
        run_episode(straight_scenario(42), replace(physical, max_braking_m_s2=cap), 42,
                    duration_s=0.15, sensor_config={'odometry': {'latency_s': 0.2}},
                    nominal_config=nominal)
    print(cap, calls)
```

Actual: the commands passed to the estimator at 0.05, 0.10 and 0.15 s are -0.15 for cap 0.15, and -0.6 for cap 0.6, with identical pre-command observations. Expected: the same nominal braking request for both runs, independently limited by the plant. Test startup and stale-essential stop branches; verify exported intended commands and estimator inputs, plus actual bounded physical braking in a moving-vehicle test. A physical plant may enforce its own limits, but do not leak these into the operational intended-command interface. Keep offline physical termination separate from operational features.

## 2. Use one essential-observation expiry policy

The receiver calculates expiry using each queue's `stale_limit_s`, but the controller's essential-sensor check uses only `essential_sensor_max_age_s`. Consequently it can accelerate while the receiver reports an essential GNSS observation stale.

```python
from secure_robot_navigation.cli import load_vehicle, load_nominal_vehicle
from secure_robot_navigation.simulation.runner import run_episode
from secure_robot_navigation.simulation.scenario import straight_scenario

p = load_vehicle('configs/vehicle.yaml')
n = load_nominal_vehicle('configs/nominal_vehicle.yaml')
for limit in (0.01, 0.5):
    result, truth = run_episode(straight_scenario(42), p, 42, duration_s=0.1,
        sensor_config={'gnss': {'stale_limit_s': limit}}, nominal_config=n)
    print(limit, truth[['timestamp_s', 'speed_m_s']].to_dict('records'))
```

Actual for both limits: speeds at 0, 0.05 and 0.10 s are 0, 0.05 and 0.10 m/s. With 10 Hz GNSS and a 0.01 s stale limit, the sample acquired at t=0 is expired at the t=0.05 decision. Expected: no positive intended acceleration at that decision; bounded braking or hold until valid essential observations recover. Use a single effective age limit for receiver validity and the essential-data gate (document precedence between per-channel and global safety limits). Assert on receiver fields and actual command issued at the same decision tick. Check odometry as well. Retain normal default nominal validation behavior.

## 3. Enforce CSV/Parquet equivalence and actual typed schema validation

Source inspection: `cli._validate_episode_artifacts()` verifies columns and episode IDs in both formats and checks row counts, but `table_frames[table] = csv_frame` means subsequent timing, key and causality checks are applied only to CSV. Declared dtype names need only be nonempty strings; they are not checked against a canonical typed contract. The original parity test checks normal observation/operational exports but not corrupted, rehashed inputs. This is a source-level finding; the reviewer could not execute Parquet validation because the local engine is missing.

Implement explicit canonical schema checks (types, allowed nulls and logical representation) and semantic CSV/Parquet parity for all four tables after documented normalization, with appropriate floating-point tolerance. Handle nested acquisition mappings and nullable types correctly. Do not trust a manifest's self-declared type strings as the schema. Reject nonfinite values where disallowed. Test valid empty/terminal-only episodes if supported. Add negative tests using actual generated episodes, mutating only a Parquet measurement or command timestamp/value while retaining columns, row counts and episode IDs and recomputing the hash; split must fail. Also test wrong types and invalid timestamps with correct hashes. Preserve correct hash verification and group partition behavior. No fake Parquet stand-ins.

## 4. Resolve the known initialization-timeout boundary

The report explicitly describes extending a test horizon to avoid a boundary failure. The reviewer independently reproduced it: `run_episode(straight_scenario(42), load_vehicle('configs/vehicle.yaml'), 42, duration_s=1.0, sensor_config={'gnss': {'dropout_probability': 1.0}, 'initialization_timeout_s': 1.0})` returns `terminal_reason='timeout'`, `timeout=True`, `controlled_stop=True`, 20 steps, zero speed. The initialization deadline and episode horizon coincide. Define and document terminal-event precedence; in this case report initialization timeout (unless a valid pose arrived by that exact deadline, in which case use the documented competing-event rule). Test just before, exactly at, and after the deadline, including last-tick arrival. Do not evade the boundary by extending the fixture horizon.

## Release and handover

These are targeted corrections within existing Milestone 1 requirements, not a new milestone or a request to redesign the simulator. Add failing regression tests first and retain before/after logs. Rerun the existing full release gate with real PyArrow, coverage >=85%, Ruff, actual split/plot, and all frozen nominal and stress tests. Include source snapshot identity and updated manifests; commit the accepted source to Git when authorized by the user (do not automatically push). Keep candidate receiver features restricted to operationally observable values and masks; simulator-side queue/audit state is not a deployable detector feature. Document sampled collision and lightweight estimator limitations without adding the deferred research algorithms.

Deliver the updated source, tests, gate logs, representative datasets, and a concise evidence matrix in `MILESTONE_1D_FINAL_REVIEW.md` and `MILESTONE_1D_FINAL_REVIEW.zip`. Stop for independent sign-off. Do not implement attacks, training, Hybrid A*, MPC or ROS.
