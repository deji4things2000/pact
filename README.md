# Secure Autonomous Robot Navigation

Simulation-only research software for studying secure motion planning of
Ackermann-steered mobile robots. The research proposal includes attack detection
and response, but this repository currently implements and validates the nominal
simulation foundation only.

## Status and scope

Milestone 1 (1A–1E) has been accepted for its defined simulation scope following
independent technical review. See
[the acceptance record](docs/milestones/milestone_1_acceptance.md) and
[baseline-preservation report](docs/milestones/milestone_1_baseline_preservation.md).
Milestone 2 is planned, not implemented.

The current implementation includes physical Ackermann dynamics with RK4
integration, actuator and collision constraints, independent nominal controller
parameters, causal sensor acquisition and delivery, observation-based nominal
state estimation, pure-pursuit navigation, versioned dataset schemas, CSV/Parquet
export, semantic validation, and scenario-group-isolated data splitting.

It does **not** implement cyberattack injection, attack detection or model training,
Hybrid A*, MPC, ROS 2/Gazebo integration, or hardware validation. No real-world
safety or certification claim is made. See
[the project specification](PROJECT_SPECIFICATION.md) for the approved research
scope and limitations.

## Repository structure

```text
.
├── .github/                 CI and Copilot instructions
├── .vscode/                 workspace settings, tasks, and launch configurations
├── configs/                 physical, nominal, sensor, and experiment settings
├── data/                    local split manifests and generated data
├── docs/
│   ├── milestones/          acceptance, preservation, and archive references
│   ├── architecture.md
│   ├── data_dictionary.md
│   ├── decisions.md
│   ├── experiment_protocol.md
│   └── progress.md
├── results/                 local simulation outputs
├── schemas/                 authoritative typed dataset schema
├── scripts/                 validation and release automation
├── src/secure_robot_navigation/
│   ├── estimation/           nominal observation-based estimator
│   └── simulation/           dynamics, sensors, scenarios, and runner
└── tests/                    unit and integration regression tests
```

Generated datasets, results, release logs, caches, and local environments are not
source-controlled. The historical Milestone 1 reports and evidence are preserved
outside the repository at:

`/Users/user_1/research_archive/pact/milestone_1/20261126T195714-0500/`

See [the archive inventory reference](docs/milestones/archive_inventory.md).
The archive is on the same local filesystem, so it is not an independent backup.

## Environment and installation

The accepted baseline was exercised with Python 3.12.2 on macOS 26.4.1 (x86_64).
Core dependencies are NumPy, SciPy, Pandas, PyArrow, Matplotlib, and PyYAML.
Development dependencies include pytest, pytest-cov, and Ruff. Exact observed
versions and Git/source identities are recorded in the acceptance document.

```bash
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
python -m pip install -e '.[dev]'
```

## Simulation and datasets

Use the experiment configuration to run the nominal seed-42 episode:

```bash
python -m secure_robot_navigation.cli simulate \
  --config configs/experiment.yaml --seed 42
```

Generate episodes and assign complete scenario groups to data partitions:

```bash
python -m secure_robot_navigation.cli generate \
  --config configs/experiment.yaml --episodes 20
python -m secure_robot_navigation.cli split \
  --config configs/experiment.yaml
```

Choose a fresh output directory when repeating dataset generation; the exporter
intentionally refuses to overwrite existing episode artifacts. Plot one exact
generated episode by its manifest episode ID:

```bash
python -m secure_robot_navigation.cli plot \
  --config configs/experiment.yaml \
  --episode-id 6605d64f3b43-5466054121da-s00000042
```

Validate CSV/Parquet artifacts and their manifest using the independent PyArrow
validator:

```bash
python scripts/validate_parquet_integrity.py \
  --manifest results/episode_straight_42_manifest.json \
  --output-dir docs/review_logs/parquet-validation
```

The validator checks exact artifact hashes, authoritative Arrow schemas, semantic
consistency, and CSV/Parquet value parity. The runtime data contract is documented
in [the data dictionary](docs/data_dictionary.md).

## Tests and release gate

Run the complete test suite, enforce the accepted simulation-core coverage
threshold, and lint the implementation:

```bash
python -m pytest -q
python -m pytest \
  --cov=secure_robot_navigation.simulation \
  --cov=secure_robot_navigation.estimation.nominal \
  --cov-fail-under=85 \
  -q
python -m ruff check src tests scripts
```

Run the complete release gate:

```bash
python scripts/release_check.py
```

The default release-gate path generates fresh representative and robustness
evidence; it does not depend on archived historical outputs. Logs and generated
evidence are written under the ignored `docs/review_logs/` directory. A specific
existing evidence set can be reused only when explicitly passed with
`--reuse-evidence-dir`.

## Future research

The proposal roadmap describes later attack/data, detector, trust-aware planning,
experimental, and ROS 2 transfer work. Those milestones require their own
implementation, validation, and authorization. Do not interpret the accepted
Milestone 1 baseline as evidence for those unimplemented capabilities.
