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

No physical robot or external network attack is used. The nominal simulator is implemented first; detector, estimation, and planning modules are documented as scaffolds until validated.
