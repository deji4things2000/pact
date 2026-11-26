# Secure Autonomous Robot Navigation — Implementation Specification

## 1. Instructions for GitHub Copilot

Act as a senior Python robotics, machine learning, and research software engineer. Implement this repository in incremental, tested milestones. This document is the source of truth for implementation, not evidence of completed research. Inspect existing files before modifying them. Preserve working code. Create actual runnable modules, configurations, tests, documentation and VS Code tasks; do not merely describe them. Never fabricate test results, trained weights, experimental metrics or citations. Report commands executed, failures, assumptions and remaining work at each milestone. Do not mark a milestone complete until its acceptance tests pass. If dependencies or hardware are unavailable, document the blocker and provide an explicit runnable fallback where scientifically appropriate. Do not silently substitute a simpler planner for Hybrid A* or MPC in final experiments.

**Research title:** Transformer-Based Cyberattack Detection and Response for Secure Motion Planning of Ackermann-Steered Mobile Robots.

**Scope:** simulation only. All attack injection must be confined to synthetic observations and commands in the local experimental simulator or isolated ROS 2 simulation. No physical robot, real vehicle, external network attack, or commercial LLM API is required. Use Python for research implementation; XML, YAML, shell and ROS launch/configuration files are permitted for infrastructure.

## 2. Research objectives

- RQ1: Can physics-informed temporal attention distinguish attacks from benign noise, aggressive turns and model mismatch better than conventional detectors?
- RQ2: Does attack-aware Hybrid A*/MPC improve safety and task completion over alert-only and fixed-stop responses?
- RQ3: What trade-offs exist among detection delay, conservative planning, collisions, trajectory quality and unnecessary stops?
- RQ4: How well does the Python-trained system transfer to ROS 2/Gazebo?
- H1: Physics-informed features improve detection robustness. H2: Adaptive planning reduces unsafe execution. H3: Uncertainty handling and safety supervision improve resilience to detection errors. These are hypotheses, not assumed outcomes.

### Conceptual attack propagation

```mermaid
flowchart TD
 A[Cyberattack: spoofing, replay, false-data injection] --> B[Compromised GNSS, LiDAR, IMU or odometry]
 B --> C[Incorrect perception and localization]
 C --> D[Compromised motion planning]
 D --> E[Unsafe steering, acceleration or braking]
 E --> F[Potential collisions, navigation failure or mission disruption]
```

This is a possible pathway, not an inevitable outcome. Command attacks may bypass upstream stages.

### Proposed implementation architecture

```mermaid
flowchart TD
 W[Scenario and simulated vehicle] --> S[Sensor models]
 S --> A[Controlled attack injection]
 A --> O[Observed telemetry and causal history]
 O --> R[Nominal dynamics residuals]
 O --> MA[Model A: temporal Transformer]
 O --> MB[Model B: temporal Transformer]
 R --> MB
 MA --> T[Calibrated detector output / trust manager]
 MB --> T
 O --> K[Attack-aware EKF]
 T --> K
 K --> P[Hybrid A* and uncertainty-aware MPC]
 T --> P
 P --> V[Independent safety supervisor]
 V --> W
 W --> G[Ground truth: evaluation and labels only]
 G --> E[Offline metrics]
```

Only one selected detector controls a given experimental run. Model C is optional. The detector may use a separate causal nominal estimator to avoid circular dependence on its own current prediction. Log timestamps and explicitly order prediction, observation, detection, estimation, planning, supervision and actuation.

## 3. Tools, resources and environments

| Component | Recommended tool |
|---|---|
| Local development | macOS, VS Code, Git, Python 3.12 virtual environment |
| Numerical simulation | NumPy, SciPy, Shapely, Matplotlib |
| Data | Pandas, PyArrow, CSV and Parquet |
| ML | PyTorch, scikit-learn, XGBoost |
| Estimation | NumPy/SciPy, FilterPy optional |
| Planning | Python Hybrid A*, CasADi with IPOPT for nonlinear MPC |
| Independent validation | Ubuntu 24.04, ROS 2 Jazzy, Gazebo Harmonic, ros_gz, RViz2, rosbag2 |
| Experiments | MLflow local tracking, Optuna optional, TensorBoard optional |
| Quality | pytest, Ruff, GitHub Actions, YAML, Docker optional |
| Research | IEEE Xplore, Zotero, Overleaf |

Optional alternatives: Nav2 Smac Hybrid-A*, robot_localization, GTSAM, OSQP, CVXPY, acados. Use only if justified and document differences. Network packet tooling (Wireshark, Scapy, NetEm) is unnecessary for the core synthetic telemetry study.

Suggested hardware: 4–8 CPU cores, 16 GB RAM, 100 GB free disk for initial work; 16+ cores, 32–64 GB RAM, 500 GB–1 TB SSD for larger experiments. GPU optional initially; 16–24 GB NVIDIA VRAM is a useful target, not a requirement. Use CPU or supported Apple MPS locally, CUDA on a separate Linux GPU host. Do not assume CUDA on macOS. Dartmouth research computing may provide A100/H200 or other GPU resources subject to allocation; verify availability and scheduler policies. Software is predominantly open source; compute, storage and publication costs are not guaranteed zero.

## 4. Repository scaffold

Create the following structure (each Python package needs `__init__.py`). Use `src` layout and a single installable package. Avoid empty placeholder implementations masquerading as completed features.

```text
secure_robot_navigation/
  README.md
  PROJECT_SPECIFICATION.md
  pyproject.toml
  requirements.txt
  .gitignore
  .github/copilot-instructions.md
  .github/workflows/ci.yml
  .vscode/settings.json
  .vscode/tasks.json
  .vscode/launch.json
  .vscode/extensions.json
  configs/{vehicle,sensors,attacks,training,planning,experiment}.yaml
  src/secure_robot_navigation/
    cli.py
    config.py
    simulation/{ackermann,environment,obstacles,scenario,runner}.py
    simulation/sensors/{gnss,imu,odometry,lidar,actuator}.py
    cybersecurity/{attack_simulator,attack_types}.py
    physics/{dynamics,residuals}.py
    data/{schema,generate_dataset,split,windows,preprocess}.py
    models/{transformer,physics_transformer,baselines,train,calibrate}.py
    estimation/{ekf,trust_manager}.py
    planning/{hybrid_astar,mpc,tracking,collision}.py
    safety/supervisor.py
    experiments/{runner,baselines,ablation,robustness,transfer}.py
    evaluation/{detection,navigation,statistics,plots}.py
  ros2_ws/src/secure_navigation_ros/
    package.xml
    setup.py
    launch/
    config/
    worlds/
    models/
    secure_navigation_ros/
  tests/{unit,integration,regression}/
  notebooks/
  scripts/
  data/{raw,processed,splits}/
  checkpoints/
  results/
  paper/
  docs/{architecture,data_dictionary,experiment_protocol,decisions,progress}.md
```

Brace notation above means separate files/directories, not literal names. Ignore generated data, weights, virtual environments, ROS build/install/log directories and secrets. Retain small synthetic test fixtures. Add a short Copilot instruction file referencing this specification and requiring milestone tests. Configure VS Code interpreter selection, pytest discovery, Ruff, terminal tasks for install/test/smoke/data/train/evaluate, and debug launch configurations for CLI commands. Use workspace-relative paths, no personal absolute paths.

## 5. Setup and command contract

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
python -m pip install -e '.[dev]'
python -m pytest -q
```

Define optional extras `ml`, `planning`, `tracking` and `dev` in pyproject.toml. Core dependencies: numpy scipy pandas pyarrow shapely matplotlib pyyaml. ML: torch scikit-learn xgboost. Planning: casadi. Tracking: mlflow optuna. Dev: pytest pytest-cov ruff. Document tested versions and generate a reproducible environment lock or frozen manifest per platform after successful installation. Install PyTorch CUDA using official platform-specific instructions; avoid blindly pinning CUDA wheels across platforms. ROS dependencies belong in package.xml/rosdep and a separate Linux environment. Verify CasADi/IPOPT availability with a tiny optimization smoke test.

Implement the following CLI contract incrementally (commands are required deliverables, not existing commands):

```bash
python -m secure_robot_navigation.cli simulate --config configs/experiment.yaml --seed 42
python -m secure_robot_navigation.cli generate --config configs/experiment.yaml --episodes 20
python -m secure_robot_navigation.cli split --config configs/experiment.yaml
python -m secure_robot_navigation.cli train --model A --config configs/training.yaml
python -m secure_robot_navigation.cli train --model B --config configs/training.yaml
python -m secure_robot_navigation.cli evaluate --config configs/experiment.yaml
python -m secure_robot_navigation.cli benchmark --config configs/experiment.yaml
python -m secure_robot_navigation.cli plot --config configs/experiment.yaml
```

Provide `--help`, input validation, meaningful exit codes, deterministic seeds, output directories and run manifests. Include a small CPU-only smoke workflow; no GPU, ROS or large download required for core tests.

## 6. Milestone 1 — nominal Python simulation

Implement state x=[x,y,psi,v], control u=[a,delta], wheelbase L. SI units and radians everywhere.

```text
dx/dt = v cos(psi)
dy/dt = v sin(psi)
dpsi/dt = v/L tan(delta)
dv/dt = a
R_min = L/tan(delta_max)
```

Use fixed-step integration (Euler initially, RK4 optional), angle wrapping, bounded speed/acceleration/braking/steering and steering rate. Forward-only initial scope. Optional first-order steering actuator: delta_dot=(delta_cmd-delta)/tau. Separate nominal and simulated parameters. Example configurable starting values, not measured hardware: L=0.26 m, dt=0.05 s, maximum steering=30 degrees, maximum speed=1 m/s. Validate all bounds and units. Model rectangular footprint and swept collision checks, not just center-point distance. Generate seeded maps, straight and curved routes, intersections, corridors, static obstacles and later dynamic obstacles with explicit motion models. Implement simple nominal tracking for simulator bring-up; label it as such, not final MPC. Controllers receive observations/estimated state, never hidden truth. Define goal tolerance, timeout, collision and stop termination separately.

Sensor models: GNSS x/y, IMU yaw rate and longitudinal acceleration, wheel odometry speed/displacement, 2D LiDAR ray ranges, steering actuator feedback. Support independent sample rates, timestamps, noise, bias, dropout, stale measurements and missingness masks. Use causal sample-and-hold or alignment; no future interpolation. LiDAR raycast against map geometry. IMU orientation is optional derived information, not assumed directly measured. Keep clean sensor observations, attacked observations and truth distinct.

Acceptance: straight-line and constant-curvature analytical tests, stationary state, steering/rate/speed limits, reproducible seed, sensor rates and noise tests, raycast geometry, collision and goal tests, nominal navigation on representative feasible maps, CSV/Parquet export, visual trajectory plot. Record nominal success and failures rather than inventing a success threshold after observing results.

## 7. Milestone 2 — synthetic attack and dataset pipeline

Implement a deterministic attack interface operating on copied synthetic messages, with configurable target, start/end, magnitude, seed and duration. Initial priority: GNSS spoofing, sensor replay, steering command manipulation. Expand to LiDAR manipulation, generic false-data injection, delay/dropout, gradual bias and combinations after initial tests. Include benign noise, sharp turns, actuator lag and parameter mismatch as nonattack cases. Never expose attack schedule, clean counterpart, truth or attack labels to the detector. Define command injection point and distinguish intended command from actual actuator feedback; safety supervisor must have a trusted final command path under the stated threat model. Do not claim protection against attacks outside that trust boundary.

Data schema (versioned):

| Group | Fields |
|---|---|
| Identifiers | episode_id, map_id, seed, timestamp_s, dt_s |
| Observations | gnss_x_m, gnss_y_m, imu_yaw_rate_rad_s, imu_accel_m_s2, wheel_speed_m_s, wheel_distance_m, lidar ranges or documented features |
| Commands/feedback | intended acceleration and steering, available measured actuator feedback |
| Availability | per-channel validity, age, missingness masks |
| Derived features | causal position, yaw-rate, velocity and other justified residuals |
| Labels (separate) | attack_active, attack_family, target_channels, onset/end |
| Metadata (separate) | scenario, parameters, attack magnitude, configuration hash |
| Truth (separate) | true state, actual applied control, collision, clearance, goal outcome |

Use Parquet as primary storage, CSV for inspection. Partition by episode or batches of episodes. Explicit feature allowlist; never train on IDs or metadata. Define mutually exclusive primary attack labels for single-attack experiments; use multi-label targets for combined attacks or report combined cases separately. Avoid overlapping class definitions (FDI is a broad family). Split by episode before windowing, with disjoint seeds and held-out maps; store split manifest. Fit imputation/scaling only on training data. Test no overlap and no future leakage. Use causal trailing windows and define endpoint label policy, warmup, masks and padding. Initial W=100 at 20 Hz (5 seconds), tune on validation only. Do not materialize every overlapping window in memory; use lazy indexing. Start with tens of episodes for smoke tests, then learning curves to determine dataset size. Example 10,000 x 60 s x 20 Hz x 40 float32 features = 1.92 GB raw numeric storage, excluding metadata, scans, windows and checkpoints.

Acceptance: attack changes only intended channels/time intervals, clean data immutable, replay uses historical observations, deterministic labels, benign episodes correctly labeled, schema round-trip, disjoint splits, feature leakage tests.

## 8. Milestone 3 — physics-informed detection

Compute one-step nominal prediction xhat_minus[t+1]=f_dt(xhat[t],u[t]) and residual r[t+1]=z[t+1]-h(xhat_minus[t+1]). Example yaw residual = measured IMU yaw rate - estimated speed/L_nom * tan(available steering feedback). Use causal state estimates, known commands, measurement masks and appropriate angular wrapping; no truth. Normalize residuals using training data only. Record uncertainty and validity when measurements are unavailable. Residuals are evidence, not attack labels.

Model A: standard temporal Transformer with input [batch,W,F], learned projection, positional/time encoding, multihead self-attention, feed-forward layers, normalization, pooling or final valid token, classification head. Model B: same backbone, raw inputs and training protocol, concatenate residuals along feature dimension [batch,W,F+P]. Match parameter budget where practicable and report exact counts. Model C optional: classification loss + lambda*physics loss only if a physically meaningful auxiliary prediction is defined; do not penalize genuine attack inconsistencies indiscriminately. Do not implement Model C before A/B are validated.

Starting hyperparameters (tunable): d_model=128, heads=4, layers=4, FFN=256, dropout=0.1, AdamW lr=3e-4, batch=128, early stopping on validation macro-F1. Reduce for CPU smoke. Use class weighting if justified, fixed seeds, checkpoint best validation model, save preprocessing and config, device auto-selection CPU/MPS/CUDA. Calibrate confidence on validation data (e.g. temperature scaling). Define sensor-specific trust evidence via target prediction or residual attribution; global attack confidence alone does not identify a compromised sensor. Evaluate unknown attacks separately; closed-set classifier cannot guarantee open-set recognition.

Baselines: residual threshold, Random Forest, XGBoost, 1D-CNN, LSTM, GRU, Model A and Model B. Use comparable data, windows, splits and tuning budgets; report feature summaries used by classical models. Include residual-only and no-attention ablations. Report macro-F1, per-class precision/recall/F1, confusion matrix, false alarm rate (define denominator), calibration, inference latency, memory, parameters, attack-onset-to-confirmation delay and missed attacks. Distinguish inference from end-to-end latency; account for warmup and confirmation hysteresis. Measure sample efficiency with learning curves.

Acceptance: tensor shape tests, masks, residual analytical tests, tiny-batch overfit sanity test, reproducible train/eval smoke, checkpoint reload, no leakage, matched A/B evaluation. No required superiority of B.

## 9. Milestone 4 — trust-aware state estimation and planning

Implement EKF with bicycle-model prediction, measurement updates, Jacobians, covariance propagation, wrapped heading innovations and numerically stable covariance update (Joseph form). Validate positive semidefinite covariance and estimator consistency. GNSS, IMU and odometry updates use available measurements; LiDAR may inform obstacle map or localization only if a scan-matching/localization model is actually implemented. Trust scores in [0,1] adjust measurement covariance or gate observations; document mapping, thresholds, hysteresis and recovery. Increase uncertainty when sensors are missing or rejected; stop when observability is inadequate. Avoid assuming all remaining sensors are trustworthy.

Hybrid A*: search continuous poses indexed by discretized x/y/heading, forward motion primitives obeying steering/curvature constraints, footprint collision checks along each primitive, admissible heuristic if claiming optimality (otherwise explicitly state no guarantee), configurable cost for distance, steering changes, obstacle proximity and uncertainty. Return explicit infeasible status. Use PythonRobotics as a reference, respect licenses and attribution. Do not silently use grid A* as final planner.

MPC: CasADi/IPOPT nonlinear optimization with bicycle dynamics, horizon H, state/reference tracking cost Q, control cost R, terminal cost Qf, speed/acceleration/braking/steering/rate constraints and collision/clearance constraints. Use warm starts, time budget, solver status checks, safe fallback on infeasibility or timeout. Initial H=15–20 steps is provisional. Use uncertainty-dependent obstacle inflation or robust clearance margin based on calibrated covariance; do not call a heuristic margin a proven chance constraint. Dynamic obstacles require documented prediction; begin static. Adapt speed, clearance, sensor weighting and replanning as trust falls. Use conservative recovery after trust restoration. Distinguish route feasibility and tracking feasibility.

Independent safety supervisor: check command bounds, reachable stopping distance (including latency), swept footprint and trusted available obstacle evidence; reject unsafe or stale commands, apply bounded controlled braking, log intervention and reason. Never access simulator truth during operational decisions. If reliable observations are insufficient, fail conservatively. No claim of formal safety guarantee without proof. Trusted supervisor and final actuator interface are explicit threat-model assumptions.

Acceptance: EKF Jacobian and covariance tests, sensor rejection/recovery tests, Hybrid A* feasible route and impossible map tests, MPC constraint and infeasibility tests, supervisor braking and stale data tests, closed-loop nominal and attacked integration runs. Report collisions even when supervisor is enabled.

## 10. Milestone 5 — experimental design and robustness

Run matched scenarios, routes, attacks and seeds. Use separate identifiers for detector models A/B/C and system baselines B0–B5:

| Baseline | Configuration |
|---|---|
| B0 | Nominal navigation without attack |
| B1 | Attacked navigation without detector |
| B2 | Detector alerts only; no adaptive response |
| B3 | Detector plus fixed controlled-stop response |
| B4 | Detector plus trust-aware estimation and adaptive Hybrid A*/MPC |
| B5 | Full framework including independent safety supervisor |

B1/B2 may have identical motion by design; distinguish alerting/latency. Run a separate matched comparison holding supervisor configuration constant across B2–B4; isolate B4 vs B5 supervisor effect. All experiments remain in simulation. Compare A/B through identical downstream policy. Ablate sensor trust, uncertainty clearance, adaptive speed, replanning and physics residuals individually. Optional oracle detector is an upper-bound diagnostic, never a deployable baseline.

Robustness: vary simulated wheelbase L_sim=L_nom*(1+epsilon) while retaining nominal residual model; vary steering actuator time constant and sensor noise independently and jointly. Example wheelbase perturbations ±10%, ±20% are provisional, justify physical ranges. Include benign and attacked episodes, unseen routes, attack intensities, sensor loss and unseen attack families. Keep held-out test configurations frozen. Report false alarms under legitimate mismatch.

Navigation metrics: episode collision rate, goal completion, minimum clearance, path length, trajectory RMSE (define reference alignment), feasible control rate, recovery time, unnecessary stops, speed reduction, supervisor interventions, solver failure/latency. Report denominators and trade-off between stopping and completion. Use episode-level confidence intervals (paired bootstrap for matched comparisons), not independent overlapping windows. Report seed variation, effect sizes, negative findings and failures. Save per-episode results, aggregate tables, plots, configuration hash, Git commit, dependency versions, device and timing methodology. MLflow optional local tracking; no external service required. Export publication-quality PDF/SVG plots and CSV tables.

Acceptance: deterministic small benchmark covering all implemented baselines, metric unit tests, matched scenario manifest, ablation flags, robustness sweep, reproducible report from saved results. Full-scale experiments only after pilot review.

## 11. Milestone 6 — ROS 2/Gazebo independent validation

Use Ubuntu 24.04 + ROS 2 Jazzy + Gazebo Harmonic, with compatible ros_gz bridge and Ackermann model in SDF/URDF. Develop on macOS but execute Gazebo/ROS on supported Linux host/VM; graphics and GPU availability may differ. Use rosdep and colcon; document exact installation and launch commands after testing. Build a separate Python ROS package with rclpy nodes for observation adaptation, synthetic attack injection, detector, trust estimator, planner/controller and supervisor. Configure topic names, message types, QoS, TF frames (map/odom/base_link), simulation clock and timestamps. Keep raw, observed and truth topics distinct; truth only evaluation. Use isolated ROS_DOMAIN_ID for experiments. Ensure final control adapter matches simulated vehicle plugin; do not assume Twist and AckermannDrive are interchangeable. Record rosbag2 and export canonical schema. Use same preprocessing and trained model for zero-shot transfer, then separately report limited adaptation on distinct data. Do not train on transfer test episodes. Validate sensor units, coordinate frames, rates and actuator behavior. Record differences from Python simulator. RViz2 visualization optional for headless runs.

Acceptance: launch world and vehicle, nominal route, bridge sensor/control messages, verify clock and frames, run isolated synthetic attack, export data, load checkpoint and evaluate transfer. If Linux/Gazebo unavailable, provide untested scaffold clearly labeled and do not claim validation.

## 12. Roadmap, quality and handoff

Indicative 16-week schedule: weeks 1–3 simulator; 3–5 attacks; 4–6 dataset; 6–9 models; 8–10 estimation; 9–12 planning; 12–14 Gazebo; 13–15 evaluation; 14–16 manuscript. Literature review throughout. Four to six months or longer may be realistic for publication-quality work. Prioritize core three attacks and A/B comparison before optional extensions. Start nominal planner integration early to avoid discovering navigation defects after training.

At every milestone: update docs/progress.md with status, exact commands, test counts, blockers, next steps; update docs/decisions.md with assumptions and changes; keep README quickstart runnable. Use type hints, docstrings, clear comments, modular interfaces, explicit units, validated YAML configuration, logging and deterministic random generators. Avoid global mutable state and hardcoded paths. Document algorithmic complexity where useful. CI should run CPU unit/integration smoke tests without ROS; separate optional ROS job. No secrets or large generated files in Git. Use licenses and attribution for reused code. Never claim research findings until measured.

### Initial Copilot task

Read this entire specification. First create the repository scaffold, dependency configuration, VS Code setup, README, test harness and Milestone 1 simulator. Execute installation and tests in the available environment. Fix failures before moving on. Produce a small reproducible nominal trajectory and CSV/Parquet export. Then proceed milestone by milestone, reporting actual verification and requesting approval for material scope changes. Do not attempt a single untested implementation of the entire research system.

## 13. Reference resources

- PythonRobotics: https://github.com/AtsushiSakai/PythonRobotics
- ROS 2 Jazzy: https://docs.ros.org/en/jazzy/
- Gazebo Harmonic: https://gazebosim.org/docs/harmonic/
- Nav2: https://docs.nav2.org/
- PyTorch: https://pytorch.org/tutorials/
- CasADi: https://web.casadi.org/docs/
- FilterPy: https://github.com/rlabbe/filterpy
- Kalman and Bayesian Filters in Python: https://github.com/rlabbe/Kalman-and-Bayesian-Filters-in-Python
- Modern Robotics: https://modernrobotics.northwestern.edu/
- Planning Algorithms: https://lavalle.pl/planning/
- MIT Underactuated Robotics: https://underactuated.mit.edu/
- scikit-learn: https://scikit-learn.org/
- PyArrow: https://arrow.apache.org/docs/python/
- MLflow: https://mlflow.org/
- Dartmouth Research Computing: https://rc.dartmouth.edu/
- IEEE Xplore: https://ieeexplore.ieee.org/
- Zotero: https://www.zotero.org/
- Overleaf: https://www.overleaf.com/

Proposal literature pointers (verify complete bibliographic metadata against IEEE before manuscript submission): autonomous vehicle cybersecurity review DOI 10.1109/ACCESS.2025.3584649; navigational sensor security review DOI 10.1109/ACCESS.2025.3578891; safety-security risk survey DOI 10.1109/OJITS.2026.3727244. Retain the proposal's other IEEE references and 2025-onward formal literature scope. Foundational software and textbooks are implementation resources, not subject to that publication-date restriction.
