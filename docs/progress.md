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

The nominal pure-pursuit bring-up controller is labeled as non-final tracking. Attack,
detector, EKF/MPC, and ROS modules remain future milestones or explicit scaffolds.
