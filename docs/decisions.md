# Decisions

- Fixed-step RK4 bicycle integration is used initially.
- The forward-only scope clamps speed to zero or positive values.
- Shapely is optional; collision checks use rectangles and sweeps implemented in NumPy/Python.
- Pytest is capped below 9 because the available pytest-asyncio plugin is not compatible with pytest 9.

## Milestone 1B decisions

- The bicycle reference is the rear axle; vehicle length/width is centered on that
  rear-axle reference frame for footprint calculations.
- Velocity integration is split at zero-speed and maximum-speed boundaries.
- Convex rectangle collision uses SAT for complete containment and edge/contact cases.
- Swept collision remains sampled; rotation uses shortest wrapped heading interpolation.
- Steering actuator uses first-order dynamics with explicit rate and angle constraints.
- Nominal navigation uses a small GNSS/odometry/IMU observation estimator, not hidden truth.
- `inf` minimum clearance is used only when no obstacle exists; it is not a measured
  contact distance of zero.

## Milestone 1C decisions

- Sensor delivery is quantized to the first completed physics tick at or after due.
- The nominal estimator uses measured pose initialization and never hidden state.
- The actuator uses `1-exp(-dt/tau)` rather than explicit Euler.
- The vehicle rear axle is the state reference; 0.08 m rear/0.08 m front overhang
  is the synthetic 0.42 m footprint assumption.
- `ideal-state-diagnostic` is explicit and never the default operational mode.

## Milestone 1D decisions

- A physical-only parameter change does not alter the nominal model fingerprint.
- Actuator command is clamped in angle and then receives one exponential
  rate-limited plant update.
- IMU acceleration is represented as interval-average realized acceleration,
  `(v_next-v_prev)/dt`.
- Nonintegral horizons are rejected rather than truncated or mislabeled.
- Initial uninitialized GNSS/pose produces a documented observation hold.
- Episode export uses exact truth CSV selection and refuses overwriting existing
  artifacts.
- Synthetic truth is only used by simulator/export code and must not be passed to detector inputs.

## Remaining Milestone 1 runtime corrections

- The plant receives the physical configuration; pure pursuit and the nominal
  estimator receive an independent immutable configuration. Direct runner calls use
  independent nominal defaults, while the CLI loads `configs/nominal_vehicle.yaml`.
  The plant clamps realized acceleration and braking to physical limits after
  controller command generation.
- Every sensor uses the same sampling/acquisition implementation at t=0 and later
  scheduled ticks. An acquisition message is immutable, carries its measurement and
  arrival times, and is delivered only when its arrival time is no later than the
  current decision time. Duplicate and obsolete sequences are rejected.
- A delayed initial GNSS message leaves the operational controller held at rest until
  the pose observation arrives or initialization times out. During operation, expired
  essential measurements produce bounded braking; their values are not presented as
  fresh observations.
- Receiver status distinguishes pending, dropped, held, stale, and not-yet-due
  acquisitions. A held sample is not consumed as a new estimator correction. Per
  channel, measurement, arrival, decision, sequence, and age remain separately logged.
- Scenario-group identity is derived from route/map geometry. Split validation checks
  the exact typed artifact set and hashes, then assigns whole groups to nonempty,
  disjoint partitions.
- The authoritative dataset registry is static and versioned, not inferred from
  generated files. Parquet uses exact Arrow types/nullability; CSV nested acquisition
  structs use canonical JSON, blank fields mean null, and non-finite numeric values are
  rejected. CSV/Parquet comparisons use absolute and relative tolerances of `1e-12`.
- Episode runtime identity includes hashes of the authoritative data schema and all
  simulator, sensor timing, actuator, environment, scenario, and estimator source
  modules that can change generated outputs.
- Both the production split path and a separate PyArrow integrity validator decode the
  stored Parquet schema and compare actual CSV/Parquet values. The split manifest also
  carries the episode-to-scenario-group map so group leakage can be independently
  rejected after generation.
- The release gate writes unique timestamped logs, its CLI-generated datasets, split
  manifest, decoded Parquet evidence, and validation outputs under that persistent log
  directory; prior evidence is not overwritten.

## Milestone 1E semantic validation and evidence

- Production and standalone artifact validation share one decoded-row semantic
  validator. It verifies selected sensor values and timestamp identities against
  acquisition rows, uses `effective_max_age_s()` and `measurement_is_usable()` for
  inclusive validity limits, and requires command message IDs to match the observation
  selected at that decision time.
- Detailed receiver `*_status` values may expose simulator queue state, so they are
  classified as operational audit fields rather than approved future detector inputs.
  Sequence/message IDs remain operational identifiers for traceability, not model
  features.
- Per-column CSV/Parquet comparisons and observed Parquet footer reports are generated
  from on-disk files. Legacy decoded filenames remain to avoid breaking consumers;
  new `decoded_from_parquet` filenames make the source explicit.
- Failed preflight logs and data are retained. The final gate reused the previously
  generated episode evidence to avoid repeating those seeds after the automation fix.
- At the initial M1E gate, the expanded negative-control list was unavailable and was
  not claimed as executed. The later acceptance-closure revision restored and ran the
  complete E-N01–E-N25 matrix; its traceability evidence is in the external archive.

## Milestone 1E acceptance closure

- Receiver-history validation reconstructs queue delivery from scheduled, valid
  acquisition messages and their configured arrival times. Received sequence IDs
  are checked against the prior delivery history; selected IDs persist while held,
  and only a newly delivered usable message can become fresh. Sequence gaps from
  dropout/not-due attempts are valid and are not treated as missing deliveries.
- Freshness-boundary tests configure the runtime sampling/stale policy before
  simulation. They do not rewrite a completed episode's manifest to claim a
  different runtime policy.
- The expanded E-N01–E-N25 matrix is an independent, mandatory release-gate step.
  The gate verifies all IDs, required production/standalone paths, exact CLI split
  cases, positive receiver-history controls, and successful expected-reason matches.
- When representative evidence is reused, the release gate rebases copied episode
  manifests to the copy and verifies each copied artifact digest before validation.
  Reused navigation seeds remain regression evidence, not fresh held-out results.

## Milestone 1 accepted baseline and preservation

- Independent technical acceptance of Milestones 1A–1E applies to the defined
  simulation research scope only. It does not claim attack detection, trained models,
  Hybrid A*, MPC, ROS 2 transfer, hardware testing, or real-world safety.
- The accepted production source, configurations, and authoritative schema are
  fingerprinted before and after repository cleanup. Cleanup is restricted to
  documentation, archival placement, ignore rules, and generated historical evidence;
  simulation and dataset runtime code remain unchanged.
- Historical reviews, correction specifications, evidence, and datasets are archived
  outside the repository only after file hashes, ZIP CRCs, archive membership, and
  readability are checked. The archive is on the same local filesystem and is not an
  independent backup.
- The working baseline is not committed or tagged by this task. A proposed baseline
  commit and tag are documented for explicit user authorization.
