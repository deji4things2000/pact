# Milestone 1D Runtime Data Dictionary

Schema version: `milestone-1d/v2`. Every episode exports four tables in both CSV and
Parquet. The episode manifest maps each of the eight unique artifact roles to one exact
path and SHA-256 digest and records the typed column names/dtypes.

The static, versioned registry in
[`schemas/authoritative_dataset_schemas.json`](../schemas/authoritative_dataset_schemas.json)
is authoritative; observed files and manifests may not define or weaken schemas.
Parquet fields use the registry's exact order, Arrow types, and nullability. CSV headers
must preserve that order, and the split gate compares decoded CSV values with stored
Parquet values (absolute and relative floating-point tolerance `1e-12`).

## Physical truth — `.csv`, `.parquet`

One row per physical state, including tick zero and exactly one terminal row.

| Field | Type / unit | Meaning |
|---|---|---|
| `episode_id`, `scenario_group`, `config_fingerprint` | string | Run identity, geometry group, full configuration/code fingerprint |
| `tick`, `channel_sequence` | integer | Physical tick and truth-row sequence |
| `scheduled` | boolean | True only for initial truth state |
| `freshness_age_s`, `timestamp_s`, `physical_time_s`, `dt_s` | seconds | Simulation clock fields |
| `x_m`, `y_m`, `psi_rad`, `speed_m_s` | float, SI | Rear-axle state; heading is radians |
| `actual_steering_rad` | float, radians | Realized plant steering, offline truth only |
| `target_accel_m_s2`, `realized_accel_m_s2` | float, m/s² | Physical bounded input and interval-average speed-change acceleration |
| `terminal_reason` | nullable string | Null until the terminal state; e.g. goal, collision, timeout, initialization timeout, or sensor expiry |

## Clean acquisition — `.acquisition.csv`, `.acquisition.parquet`

One audit record for each sensor channel at each physics tick, including not-due
samples. This stream is not passed to the operational estimator.

| Field | Type / unit | Meaning |
|---|---|---|
| `channel`, `sequence` | string, integer | Channel and acquisition-attempt sequence |
| `episode_id`, `tick` | string, integer | Episode and physical acquisition tick |
| `measurement_time_s`, `arrival_time_s` | float, seconds | Acquisition time and configured arrival time |
| `valid`, `scheduled`, `dropped` | boolean | Audit-only sample/delivery state |
| `status` | string | `not_due`, `dropped`, or `acquired` |
| `values`, `units` | struct/mapping | Channel-specific sampled values and units; CSV uses canonical JSON objects |

Channel values include GNSS `gnss_x_m`, `gnss_y_m`; IMU yaw rate and interval-average
realized acceleration; odometry wheel speed, `wheel_distance_m`, and noisy steering
measurement; LiDAR ranges; and steering feedback. Wheel distance is the integrated
physical path length since the prior scheduled odometry acquisition, plus configured
odometry distance noise and bias. The t=0 IMU acceleration convention is zero because
no completed physical interval exists yet.

## Receiver observations — `.observations.csv`, `.observations.parquet`

One row per decision timestamp, including t=0. For every channel,
`{channel}_valid`, `_fresh`, `_sequence`, `_received_sequence`,
`_measurement_time_s`, `_arrival_time_s`, `_decision_time_s`, `_age_s`, `_stale`,
and `_status` identify current receiver state. Status is `valid`, `held`, `pending`,
`dropped`, `stale`, or `not_due`. A dropped acquisition is not delivered; a prior
sample may remain held until its age limit expires. Measurement and arrival times are
never backdated to the decision time.

Values are `gnss_x_m`, `gnss_y_m`, `imu_yaw_rate_rad_s`, `imu_accel_m_s2`,
`wheel_speed_m_s`, `wheel_distance_m`, `lidar_ranges` (JSON-encoded ranges in metres),
and `steering_feedback_rad`. Missing values remain null; they are not replaced with
zero.

## Operational command/estimate — `.operational.csv`, `.operational.parquet`

One row per issued physical interval. It includes `command_issue_time_s`,
`command_application_start_s`, `command_application_end_s`,
`estimator_decision_time_s`, `message_ids_used`, command-time estimated x/y/heading/
speed, and `intended_accel_m_s2`/`intended_steering_rad`. It excludes physical applied
controls, ground truth, acquisition dropout labels, and clean counterpart values.

## Feature allowlist and join rules

Candidate observable features for later authorized work are sensor values, receiver
validity/freshness/age masks, measurement/arrival/decision timestamps, wheel distance,
measured steering feedback, and causal estimator state. Episode/map/seed IDs, scenario
and configuration metadata, clean acquisition values, physical truth, actual plant
controls, termination outcomes, and any future attack schedule/label are excluded.
Every operational message ID must resolve to a corresponding acquisition sequence
whose arrival is no later than the command issue time. Truth and operational data join
on episode and physical tick only for offline evaluation.

CSV is for inspection; Parquet is the typed analytical export. The split gate validates
the exact eight role paths, hashes, four schemas, IDs, tick keys, causal timestamps,
and row-count consistency before assigning whole `scenario_group` values. No detector
training, attack labels, or attack datasets are implemented in this milestone.

An independent PyArrow validator is available as
`python scripts/validate_parquet_integrity.py --manifest PATH --output-dir DIR`. It
decodes the files from disk, compares CSV/Parquet semantics, validates the static
schemas, and emits decoded CSV/JSONL, schema and metadata evidence, and a report. CSV
nulls are empty cells; literal NaN and Infinity are invalid. Nested acquisition
`values` and `units` use canonical JSON, with absent struct members interpreted as null
in the corresponding typed Parquet struct.

## Milestone 1E semantic rules and feature categories

The shared semantic validator is used by both production splitting and independent
Parquet validation. A valid LiDAR acquisition and its receiver observation must
contain exactly the configured number of finite ranges, each between zero and the
configured maximum range in metres. Observation ticks must cover the initial state
and every physical tick exactly once. Selected and received per-channel sequence
identifiers must resolve to real acquisition rows, with recorded measurement and
arrival times consistent with that row. Command issue/decision times and the
application interval must align with the corresponding adjacent truth timestamps.

For each receiver channel, fresh implies valid, stale excludes valid and fresh, and
the `valid`, `held`, and `stale` status labels must agree with those flags. Missing
receiver measurements remain null; an invalid channel cannot expose a measurement
value. Selected values, measurement timestamps, arrival timestamps, and age fields are
checked against the referenced acquisition record. `valid` is recomputed from
acquisition validity, causal arrival, and the strictest channel/essential sensor age
limit; the freshness boundary is inclusive. Acquisition sequences must be unique and
increasing, and acquisition timestamps and configured latency must agree with their
physical ticks. Command message IDs must equal the selected per-channel sequence IDs in
that command's decision observation and must have arrived by issue time.

`message_ids_used` and per-channel sequence IDs are operational identifiers for causal
audit and referential integrity, not approved model features. Receiver
validity/freshness/staleness masks and causal estimates/measurements may be considered
features. The detailed `*_status` fields are classified as `operational_audit_field`
because distinctions such as “dropped” versus “pending” can reveal hidden
acquisition/queue state; they are not approved deployable detector inputs. The
authoritative schema JSON records a unit, feature class, and rationale for every field.

The validator emits actual per-file Arrow schema and Parquet footer metadata, not
manifest copies. Its aggregate evidence includes row counts, scalar/nested-array
comparison counts, null counts, mismatch and discrepancy fields, temporal checks,
feature classifications, artifact hashes, and independently decoded files. Parquet
decoded files are named `*.decoded_from_parquet.csv` and
`*.decoded_from_parquet.jsonl` (legacy `*.decoded.*` names remain available). Footer
reports include observed Arrow field types and Parquet row-group/column physical and
logical types, compression, size, encoding, and available statistics. Negative controls
include the retained M1D N01–N25 manifest/artifact matrix and M1E semantic controls,
exercised against both validators. The exact expanded N01–N25 list described by the
supplied M1E material was not present as a standalone workspace file and is not claimed
as reproduced.

The M1E report and evidence archive are
`MILESTONE_1E_PARQUET_VALIDATION_REPORT.md` and
`MILESTONE_1E_PARQUET_VALIDATION_EVIDENCE.zip`.
