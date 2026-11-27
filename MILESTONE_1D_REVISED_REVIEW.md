# MILESTONE 1D — Revised Independent Release-Blocker Review

**Review date:** 2026-11-26
**Scope:** remediation of MILESTONE_1D_RELEASE_BLOCKERS.md only.
Milestone 2, attacks, training, final EKF, Hybrid A*, MPC, and ROS are not implemented.

## 1. Independent Findings Addressed

### P0 physical/nominal isolation

- [vehicle_config.py](/Users/user_1/pact/src/secure_robot_navigation/simulation/vehicle_config.py)
  defines the authoritative immutable nominal configuration.
- [runner.py](/Users/user_1/pact/src/secure_robot_navigation/simulation/runner.py)
  accepts separate `nominal_config` and `params`; it passes nominal wheelbase,
  speed, steering, acceleration and braking to `pure_pursuit_control_result`.
- [cli.py](/Users/user_1/pact/src/secure_robot_navigation/cli.py) loads and passes
  the nominal and physical configurations independently.
- End-to-end spy test:
  [test_m1d_reviewer_findings.py](/Users/user_1/pact/tests/integration/test_m1d_reviewer_findings.py)
  verifies physical wheelbase/tau changes do not change the controller spy argument.

### P0 acquisition/delivery

- [sensor_messages.py](/Users/user_1/pact/src/secure_robot_navigation/simulation/sensor_messages.py)
  defines immutable acquisition and delivered message contracts and FIFO latency queue.
- [runner.py](/Users/user_1/pact/src/secure_robot_navigation/simulation/runner.py)
  acquires t=0 and scheduled tick samples, applies latency, and delivers only
  messages available to the estimator decision time.
- [sensor_clock.py](/Users/user_1/pact/src/secure_robot_navigation/simulation/sensor_clock.py)
  preserves rational exact schedules.
- Integration coverage records acquisition and delivered files separately.
- Wheel displacement is included in delivered/operational acquisition values.

### P0 estimator and command timing

- [nominal.py](/Users/user_1/pact/src/secure_robot_navigation/estimation/nominal.py)
  uses no hidden truth or applied physical control.
- [runner.py](/Users/user_1/pact/src/secure_robot_navigation/simulation/runner.py)
  captures `command_estimate_*` before issuing the command and separately records
  the post-step estimate.
- The startup GNSS dropout case uses an initialization hold.

### P0 identity/schema/partition

- Full run fingerprint includes geometry, route, horizon, tolerance, mode,
  physical/nominal/sensor configuration and schema/code identity.
- Stable scenario group and unique episode ID are included in manifests.
- [runner.py](/Users/user_1/pact/src/secure_robot_navigation/simulation/runner.py)
  writes strict v2 metadata, artifact paths, SHA-256 hashes, git state and versions.
- [cli.py](/Users/user_1/pact/src/secure_robot_navigation/cli.py) split validation
  rejects fake manifests and missing required hashes/artifacts.
- The plot path selects exact truth artifacts from the matching manifest.

### P1 geometry

- [scenario.py](/Users/user_1/pact/src/secure_robot_navigation/simulation/scenario.py)
  validates finite geometry and route segment curvature.
- [collision.py](/Users/user_1/pact/src/secure_robot_navigation/simulation/collision.py)
  uses rear-axle corner radius and swept sampled clearance.

## 2. Evidence Matrix

| Blocker | Runtime capability | Regression |
|---|---|---|
| Runtime nominal controller isolation | runner calls pure-pursuit with NominalVehicleConfig | controller spy test |
| Physical mismatch does not change nominal call | nominal wheelbase remains 0.26 | parameter isolation integration test |
| Real latency queue | SensorDeliveryQueue arrival/decision comparison | latency acquisition/delivery test |
| Initial sensor acquisition | t=0 acquire and audit every channel | startup acquisition test |
| Estimator no truth fallback | runner initializes only from GNSS measurements | 100% dropout hold test |
| Command estimate separation | command_estimate fields in operational rows | export integration test |
| Full episode fingerprint | scenario group/config fingerprint/episode ID | manifest test |
| Missing hash rejection | split requires nonempty hash table and eight artifacts | manifest negative tests |
| Exact plot selection | plot reads artifact_paths exact truth CSV | plot implementation |

## 3. Actual Validation

Final pytest result:

```text
50 tests passed
```

Ruff:

```text
All checks passed
```

Implemented core coverage:

```text
91%
```

The 85% release gate was enforced with coverage fail-under.

## 4. Validation Suites

The release gate runs:

- 200-series nominal validation
- 300-series nominal validation
- 400-series nominal validation
- 400-series matched oracle validation
- seed 4243 CLI smoke
- exact split and plot checks

Suite outputs are in [docs/review_logs](/Users/user_1/pact/docs/review_logs).

## 5. Remaining Limitations

- Swept collision remains sampled.
- Benign stale/out-of-order queues are implemented but require broader independent testing.
- The estimator is nominal and not an attack-aware EKF.
- Dynamic obstacles remain deferred.
- Milestone 2 remains unimplemented.

## 6. Reproducibility

```bash
python -m pip install -e '.[dev]'
python -m pytest -q
python -m pytest --cov=secure_robot_navigation.simulation \
  --cov=secure_robot_navigation.estimation.nominal \
  --cov-fail-under=85 -q
ruff check src tests scripts
python scripts/release_check.py
python scripts/nominal_validation.py
python scripts/oracle_validation.py
python -m secure_robot_navigation.cli simulate \
  --config configs/experiment.yaml --seed 4243
python -m secure_robot_navigation.cli split --config configs/experiment.yaml
python -m secure_robot_navigation.cli plot --config configs/experiment.yaml \
  --episode-id <exact_episode_id>
```

Git commit: `77bf1d613b937c273d77e808ced16207d7bb467f`

## 7. Release Decision

This revised automated review gate passed its tests and coverage gates. It does not
declare Milestone 1 complete or approved. Independent technical review is required
before any Milestone 2 work.
