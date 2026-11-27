# Architecture

Milestones 1A–1E are independently accepted for the simulation-only scope. This
document describes the accepted nominal simulator; detector, attack, and advanced
planning components remain outside the implementation.

Milestone 1 is a local, deterministic nominal-vehicle simulation. YAML configuration selects a physical vehicle, an independent nominal controller
model, sensor models, experiment settings, and output paths. At each simulation tick,
`run_episode()` acquires scheduled immutable sensor messages, queues them by configured
latency, exposes only arrivals available at the decision time, updates the nominal
estimator, issues a pure-pursuit command, applies physical plant limits, integrates the
bicycle model, and checks swept footprint collisions.

Ground-truth state and applied control are exported only through the nominal trajectory
interface. Future detector inputs must consume copies of observed telemetry, not this
truth stream.

## Milestone 1C

Sensor schedules are independent rational tick streams. The nominal estimator
predicts and corrects only from delivered observations. The controller supports an
explicit ideal-state diagnostic or the default observation-only operational mode.

Milestone 1B separates physical truth, clean observations, operational observations,
intended commands, bounded/applied commands, and estimated state. Independent sensor
timestamps and causal sample/hold behavior are represented in the runner.

## Remaining Milestone 1D runtime corrections

The CLI loads `PhysicalVehicleConfig` from `configs/vehicle.yaml` and the immutable
`NominalVehicleConfig` from `configs/nominal_vehicle.yaml`. Direct runner calls default
to the independent nominal defaults; they never derive controller settings from plant
parameters. Physical acceleration, braking, steering angle/rate, and actuator response
are enforced in the plant after command generation.

The t=0 acquisition follows the same sensor sampling/noise/dropout function as later
ticks. Valid messages are delivered only when `arrival_time_s <= decision_time_s`;
dropouts are audit records, not receiver values. During startup the vehicle holds
until an observed pose initializes the estimator or the bounded initialization timeout
expires. While moving, stale essential GNSS/odometry leads to bounded braking. The
nominal predictor uses prior available IMU data and previously issued nominal commands;
it does not rewind time or use simulator truth.

Truth, clean acquisition, delivered operational observations, and command/estimate
logs are separate typed tables with exact role paths and hashes. Partitioning validates
the four table pairs and assigns complete `scenario_group` groups, never individual
episode IDs. `ideal-state-diagnostic` remains explicit and excluded from operational
splits.

## Milestone 1E semantic integrity

The production split validator and the standalone PyArrow validator both call
`semantic_validation.validate_episode_semantics()` on rows decoded from Parquet.
This shared boundary checks operational and acquisition LiDAR scans against the
configured ray count and range, resolves every selected/received channel sequence to
an acquisition record, checks observation values and timestamps against selected
messages, re-computes freshness with the configured channel/essential age limits,
requires an observation row for every physical tick, aligns command intervals and
message references with adjacent truth timestamps, and enforces consistent validity,
freshness, stale, and receiver-state fields. Acquisition sequence/tick/latency
consistency is verified as well. The standalone validator separately decodes CSV and
Parquet and emits observed Arrow schema, footer metadata, and per-column comparison
evidence.

Receiver values such as “valid,” “fresh,” and “stale” describe information available
at the receiver. More specific queue states such as “pending,” “dropped,” and “not
due” are retained for offline audit but may depend on simulator-side scheduling
knowledge; they are therefore excluded from the future operational feature allowlist.
Per-field feature classes and rationales are published in the authoritative schema.
M1E negative evidence records expected and actual rejection reasons and original/
modified artifact hashes for each validator invocation.
