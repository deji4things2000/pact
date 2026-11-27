# Secure Autonomous Robot Navigation

Simulation-only research framework from `PROJECT_SPECIFICATION.md`.

## Quickstart

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
python -m pip install -e '.[dev]'
python -m pytest -q
python -m secure_robot_navigation.cli --help
python -m secure_robot_navigation.cli simulate --config configs/experiment.yaml --seed 42
python -m secure_robot_navigation.cli generate --config configs/experiment.yaml --episodes 20
python -m secure_robot_navigation.cli split --config configs/experiment.yaml
python -m secure_robot_navigation.cli train --model A --config configs/training.yaml
python -m secure_robot_navigation.cli train --model B --config configs/training.yaml
python -m secure_robot_navigation.cli evaluate --config configs/experiment.yaml
python -m secure_robot_navigation.cli benchmark --config configs/experiment.yaml
python -m secure_robot_navigation.cli plot --config configs/experiment.yaml
```

Milestone 1D corrective implementation: nominal dynamics and geometry, actuator
behavior, observation-based estimator, scenario families, episode data separation,
and metrics are implemented. Independent technical review is still required.
`train`, `evaluate`, and `benchmark` remain unsupported and return exit status 2.

## Milestone 1C

Sensor samples use exact tick scheduling, the nominal estimator consumes observations
only, and pure pursuit uses cumulative-arc-length reference projection. The
`ideal-state-diagnostic` controller mode is available for isolated tracking tests;
the default `operational` mode uses estimated state. Milestone 2 is not implemented.

## Milestone 1D

Milestone 1D is a release-correction gate. Physical and nominal vehicle parameters
are isolated, horizons are integral multiples of the timestep, actuators use a single
rate constraint, observations are delivered causally, and exports include separate
truth/acquisition/operational schemas. The M1D review is for independent approval;
Milestone 2 is blocked.

The physical plant configuration is `configs/vehicle.yaml`; controller and estimator
parameters are independently loaded from `configs/nominal_vehicle.yaml`. Sensor
messages are acquired at t=0 and on scheduled ticks, then delivered by arrival time.
Operational commands use only measurements available at their decision timestamp.
`scripts/release_check.py` runs the repeatable release gates; its outputs use isolated
temporary directories and retain logs under `docs/review_logs/`.

No physical robot or external network attack is used. The nominal simulator is implemented first; detector, estimation, and planning modules are documented as scaffolds until validated.

## Milestone 1E status

Milestone 1E is a semantic-validation and evidence correction pass. Shared runtime
checks now validate LiDAR arrays, sensor sequence references, complete observation
timelines, command intervals, and freshness-state consistency in both the production
split validator and the independent PyArrow validator. `message_ids_used` is an
operational audit identifier, and simulator-only receiver queue statuses are not
approved model inputs. The final gate passed 155 tests, 88.49% combined simulation/
estimator/semantic-validator line coverage, Ruff, and 66 positive/negative validator
controls. Fresh seeds 900–909 completed 50/50 operational and 50/50 matched
ideal-state-diagnostic episodes, without collisions or timeouts. Representative and
robustness datasets and actual Parquet-footer evidence are in the M1E review package.

Independent technical review remains required. The exact expanded N01–N25 matrix
described in the supplied M1E material was not present as a standalone repository
file; the evidence therefore includes the retained M1D N01–N25 controls plus the
M1E-specific S01–S06 semantic controls, and does not claim that the missing matrix
was reproduced exactly. Milestone 2 remains blocked.
