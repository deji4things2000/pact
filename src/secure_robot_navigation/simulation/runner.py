import hashlib
import json
import math
import subprocess
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import pandas as pd
import pyarrow as pa
import pyarrow.parquet as pq

from ..data_schema import (
    TABLE_FIELDS,
    arrow_schema,
    schema_manifest,
)
from ..estimation.nominal import NominalObservationEstimator
from .ackermann import (
    Control,
    State,
    VehicleParams,
    apply_actuator,
    rk4_step,
)
from .collision import (
    minimum_obstacle_clearance,
    swept_collision,
    swept_minimum_clearance,
)
from .fingerprint import canonical_fingerprint
from .scenario import Scenario, validate_scenario
from .sensor_clock import (
    SensorSchedule,
    effective_max_age_s,
    measurement_is_usable,
)
from .sensor_messages import (
    CHANNELS,
    acquire_sensor_batch,
    make_sensor_pipeline,
    message_record,
)
from .tracking import pure_pursuit_control_result
from .vehicle_config import NominalVehicleConfig


def json_safe(value):
    if isinstance(value, dict):
        return {key: json_safe(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [json_safe(item) for item in value]
    if isinstance(value, float) and not math.isfinite(value):
        return None
    return value


def _source_fingerprint() -> str:
    source_files = (
        Path(__file__),
        Path(__file__).with_name("ackermann.py"),
        Path(__file__).with_name("collision.py"),
        Path(__file__).with_name("environment.py"),
        Path(__file__).with_name("fingerprint.py"),
        Path(__file__).with_name("scenario.py"),
        Path(__file__).with_name("sensor_clock.py"),
        Path(__file__).with_name("sensor_messages.py"),
        Path(__file__).with_name("tracking.py"),
        Path(__file__).with_name("vehicle_config.py"),
        Path(__file__).parents[1] / "data_schema.py",
        Path(__file__).parents[1] / "estimation" / "nominal.py",
    )
    digest = hashlib.sha256()
    for source_file in source_files:
        digest.update(source_file.name.encode("utf-8"))
        digest.update(source_file.read_bytes())
    return digest.hexdigest()


@dataclass(frozen=True)
class EpisodeResult:
    episode_id: str
    map_id: str
    seed: int
    collision: bool
    goal_reached: bool
    timeout: bool
    controlled_stop: bool
    steps: int
    final_distance_m: float
    distance_traveled_m: float
    minimum_clearance_m: float
    simulation_duration_s: float
    tracking_rmse_m: float
    max_velocity_m_s: float
    max_steering_rad: float
    max_steering_rate_rad_s: float
    max_acceleration_m_s2: float
    max_braking_m_s2: float
    terminal_reason: str


def run_episode(
    scenario: Scenario,
    params: VehicleParams,
    seed: int,
    duration_s: float = 20.0,
    goal_tolerance_m: float = 0.20,
    export_prefix: str | Path | None = None,
    sensor_config: dict | None = None,
    controller_mode: str = "operational",
    nominal_config: NominalVehicleConfig | None = None,
) -> tuple[EpisodeResult, pd.DataFrame]:
    if controller_mode not in {"operational", "ideal-state-diagnostic"}:
        raise ValueError("controller_mode must be operational or ideal-state-diagnostic")
    sensor_config = sensor_config or {}
    nominal_config = nominal_config or NominalVehicleConfig()
    if not math.isfinite(duration_s) or duration_s <= 0:
        raise ValueError("duration_s must be positive and finite")
    if not math.isfinite(goal_tolerance_m) or goal_tolerance_m <= 0:
        raise ValueError("goal_tolerance_m must be positive and finite")
    step_count = duration_s / params.dt_s
    if not math.isclose(step_count, round(step_count), rel_tol=0.0, abs_tol=1e-9):
        raise ValueError(
            "duration_s must be an integral multiple of vehicle dt_s; "
            f"got duration={duration_s:.12g}, dt={params.dt_s:.12g}"
        )
    steps = round(step_count)
    initialization_timeout_s = float(sensor_config.get("initialization_timeout_s", 1.0))
    essential_age_config = sensor_config.get("essential_sensor_max_age_s", 0.5)
    essential_sensor_max_age_s = (
        None if essential_age_config is None else float(essential_age_config)
    )
    if (
        not math.isfinite(initialization_timeout_s)
        or initialization_timeout_s <= 0
        or (
            essential_sensor_max_age_s is not None
            and (
                not math.isfinite(essential_sensor_max_age_s)
                or essential_sensor_max_age_s <= 0
            )
        )
    ):
        raise ValueError(
            "initialization timeout must be positive and finite; essential-sensor "
            "age limit must be positive and finite or null"
        )
    unknown_root_settings = set(sensor_config) - {
        *CHANNELS,
        "initial_pose",
        "initialization_timeout_s",
        "essential_sensor_max_age_s",
    }
    if unknown_root_settings:
        raise ValueError(f"unsupported sensor settings: {sorted(unknown_root_settings)}")
    initial_pose_config = sensor_config.get("initial_pose", {})
    if set(initial_pose_config) - {
        "heading_prior_rad",
        "heading_prior_source",
        "heading_prior_std_rad",
    }:
        raise ValueError("unsupported initial_pose setting")
    heading_prior = float(initial_pose_config.get("heading_prior_rad", 0.0))
    heading_prior_std = float(initial_pose_config.get("heading_prior_std_rad", math.pi))
    heading_prior_source = str(
        initial_pose_config.get("heading_prior_source", "configured_external_prior")
    ).strip()
    if not math.isfinite(heading_prior) or not math.isfinite(heading_prior_std) or heading_prior_std < 0:
        raise ValueError("heading prior and uncertainty must be finite; uncertainty nonnegative")
    if not heading_prior_source or "truth" in heading_prior_source.lower():
        raise ValueError("heading prior source must be explicit and independent of simulator truth")
    validate_scenario(
        scenario,
        math.tan(nominal_config.max_steering_rad) / nominal_config.wheelbase_m,
    )
    gnss_cfg = sensor_config.get("gnss", {})
    imu_cfg = sensor_config.get("imu", {})
    odom_cfg = sensor_config.get("odometry", {})
    lidar_cfg = sensor_config.get("lidar", {})
    gnss_schedule = SensorSchedule(float(gnss_cfg.get("rate_hz", 10.0)), params.dt_s)
    imu_schedule = SensorSchedule(float(imu_cfg.get("rate_hz", 20.0)), params.dt_s)
    odom_schedule = SensorSchedule(float(odom_cfg.get("rate_hz", 20.0)), params.dt_s)
    lidar_schedule = SensorSchedule(float(lidar_cfg.get("rate_hz", 10.0)), params.dt_s)
    feedback_schedule = SensorSchedule(
        float(sensor_config.get("steering_feedback", {}).get("rate_hz", 20.0)),
        params.dt_s,
    )
    sensor_pipeline = make_sensor_pipeline(sensor_config)

    scenario_seed = np.random.SeedSequence(seed)
    stream_names = ("gnss", "imu", "odometry", "lidar", "steering_feedback")
    rngs = dict(zip(stream_names, map(np.random.default_rng, scenario_seed.spawn(5)), strict=True))

    state = State(*scenario.start)
    # Operational estimator starts without ground truth. It initializes only from
    # a valid observation update below.
    estimator = NominalObservationEstimator(
        initialized=False,
        heading_prior_rad=heading_prior,
        max_imu_age_s=sensor_pipeline.queues["imu"].stale_limit_s,
        max_speed_m_s=nominal_config.max_speed_m_s,
        wheelbase_m=nominal_config.wheelbase_m,
    )
    last_issued_control = Control()
    actual_steering = 0.0
    route_progress = 0.0
    distance_traveled = 0.0
    minimum_clearance = minimum_obstacle_clearance(state, params, scenario.map_data)
    tracking_errors: list[float] = []
    max_velocity = abs(state.v)
    max_steering = abs(actual_steering)
    max_steering_rate = 0.0
    max_acceleration = 0.0
    max_braking = 0.0
    applied_control = Control()
    interval_realized_accel = 0.0
    distance_since_odom_sample_m = 0.0
    last_measurements: dict[str, object] = {}
    last_message_ids: dict[str, int | None] = {channel: None for channel in CHANNELS}
    last_expected_arrivals: dict[str, tuple[int, float] | None] = {
        channel: None for channel in CHANNELS
    }

    truth_rows: list[dict] = []
    observation_rows: list[dict] = []
    acquisition_rows: list[dict] = []
    operational_rows: list[dict] = []
    fingerprint_payload = {
        "schema_version": "milestone-1d/v2",
        "code_identity_sha256": _source_fingerprint(),
        "map_id": scenario.map_id,
        "map_bounds": [
            scenario.map_data.xmin,
            scenario.map_data.ymin,
            scenario.map_data.xmax,
            scenario.map_data.ymax,
        ],
        "obstacles": [[o.xmin, o.ymin, o.xmax, o.ymax] for o in scenario.map_data.obstacles],
        "start": scenario.start,
        "goal": scenario.goal,
        "waypoints": scenario.waypoints,
        "seed": seed,
        "duration_s": duration_s,
        "goal_tolerance_m": goal_tolerance_m,
        "controller_mode": controller_mode,
        "physical_config": params.__dict__,
        "nominal_config": nominal_config.__dict__,
        "sensor_config": sensor_config,
        "heading_prior": {
            "source": heading_prior_source,
            "heading_rad": heading_prior,
            "standard_deviation_rad": heading_prior_std,
        },
    }
    scenario_group = canonical_fingerprint(
        {
            key: fingerprint_payload[key]
            for key in ("map_id", "map_bounds", "obstacles", "start", "goal", "waypoints")
        }
    )[:12]
    scenario_hash = canonical_fingerprint(fingerprint_payload)[:12]
    episode_id = f"{scenario_group}-{scenario_hash}-s{seed:08d}"

    def record_truth(t_physical: float, terminal_reason: str = "", tick: int = 0) -> None:
        truth_rows.append(
            {
                "episode_id": episode_id,
                "scenario_group": scenario_group,
                "config_fingerprint": canonical_fingerprint(fingerprint_payload),
                "tick": tick,
                "scheduled": tick == 0,
                "channel_sequence": tick,
                "freshness_age_s": 0.0,
                "timestamp_s": t_physical,
                "physical_time_s": t_physical,
                "dt_s": params.dt_s,
                "x_m": state.x,
                "y_m": state.y,
                "psi_rad": state.psi,
                "speed_m_s": state.v,
                "actual_steering_rad": actual_steering,
                "target_accel_m_s2": applied_control.acceleration,
                "realized_accel_m_s2": interval_realized_accel,
                "terminal_reason": terminal_reason,
            }
        )

    record_truth(0.0)

    def usable_message(channel: str, message, decision_time_s: float) -> bool:
        max_age_s = effective_max_age_s(
            channel,
            sensor_config.get(channel, {}).get("stale_limit_s"),
            essential_sensor_max_age_s,
        )
        return bool(
            message is not None
            and measurement_is_usable(
                valid=message.valid,
                measurement_time_s=message.measurement_time_s,
                arrival_time_s=message.arrival_time_s,
                decision_time_s=decision_time_s,
                max_age_s=max_age_s,
            )
        )

    def consume_deliveries(decision_time_s: float, scheduled_now: dict[str, bool]) -> None:
        newly_received = {}
        for channel in CHANNELS:
            if scheduled_now.get(channel, False):
                last_expected_arrivals[channel] = (
                    sensor_pipeline.sequences[channel],
                    decision_time_s + sensor_pipeline.queues[channel].latency_s,
                )
        for channel in CHANNELS:
            ready = sensor_pipeline.queues[channel].deliver_available(decision_time_s)
            if ready:
                message = ready[-1]
                newly_received[channel] = message
                if message.valid:
                    last_measurements[channel] = message
                    last_message_ids[channel] = message.sequence

        gnss = newly_received.get("gnss")
        odometry = newly_received.get("odometry")
        imu = newly_received.get("imu")
        gnss_usable = usable_message("gnss", gnss, decision_time_s)
        odometry_usable = usable_message("odometry", odometry, decision_time_s)
        imu_usable = usable_message("imu", imu, decision_time_s)
        estimator.update(
            measurement_time_s=decision_time_s,
            gnss_valid=gnss_usable,
            gnss_x_m=gnss.values.get("gnss_x_m") if gnss_usable else None,
            gnss_y_m=gnss.values.get("gnss_y_m") if gnss_usable else None,
            odometry_valid=odometry_usable,
            wheel_speed_m_s=(
                odometry.values.get("wheel_speed_m_s") if odometry_usable else None
            ),
            imu_valid=imu_usable,
            imu_yaw_rate_rad_s=(
                imu.values.get("imu_yaw_rate_rad_s") if imu_usable else None
            ),
            gnss_measurement_time_s=gnss.measurement_time_s if gnss_usable else None,
            odometry_measurement_time_s=(
                odometry.measurement_time_s if odometry_usable else None
            ),
            imu_measurement_time_s=imu.measurement_time_s if imu_usable else None,
            issued_accel_m_s2=last_issued_control.acceleration,
            issued_steering_rad=last_issued_control.steering,
        )
        observation = {
            "episode_id": episode_id,
            "tick": round(decision_time_s / params.dt_s),
            "decision_time_s": decision_time_s,
        }
        for channel in CHANNELS:
            current = newly_received.get(channel)
            held = last_measurements.get(channel)
            selected = current if current is not None and current.valid else held
            age_s = (
                decision_time_s - selected.measurement_time_s
                if selected is not None
                else math.nan
            )
            age_limit = effective_max_age_s(
                channel,
                sensor_config.get(channel, {}).get("stale_limit_s"),
                essential_sensor_max_age_s,
            )
            is_usable = bool(
                selected is not None
                and measurement_is_usable(
                    valid=selected.valid,
                    measurement_time_s=selected.measurement_time_s,
                    arrival_time_s=selected.arrival_time_s,
                    decision_time_s=decision_time_s,
                    max_age_s=age_limit,
                )
            )
            expired = selected is not None and not is_usable
            is_valid = is_usable
            if current is not None:
                status = "stale" if expired or current.stale else "valid" if current.valid else "dropped"
            elif sensor_pipeline.queues[channel]._queue or (
                last_expected_arrivals[channel] is not None
                and last_expected_arrivals[channel][1] > decision_time_s + 1e-12
            ):
                status = "pending"
            elif (
                last_expected_arrivals[channel] is not None
                and (
                    last_message_ids[channel] is None
                    or last_message_ids[channel] < last_expected_arrivals[channel][0]
                )
            ):
                status = "dropped"
            elif held is not None:
                status = "stale" if expired else "held"
            else:
                status = "not_due"
            observation.update(
                {
                    f"{channel}_valid": is_valid,
                    f"{channel}_fresh": bool(
                        current is not None and usable_message(channel, current, decision_time_s)
                    ),
                    f"{channel}_sequence": selected.sequence if selected is not None else None,
                    f"{channel}_received_sequence": (
                        current.sequence if current is not None else None
                    ),
                    f"{channel}_measurement_time_s": (
                        selected.measurement_time_s if selected is not None else None
                    ),
                    f"{channel}_arrival_time_s": (
                        selected.arrival_time_s if selected is not None else None
                    ),
                    f"{channel}_decision_time_s": decision_time_s,
                    f"{channel}_age_s": age_s if selected is not None else None,
                    f"{channel}_stale": bool(expired or (current and current.stale)),
                    f"{channel}_status": status,
                }
            )
            if channel == "gnss":
                observation["gnss_x_m"] = (
                    selected.values.get("gnss_x_m") if is_valid else None
                )
                observation["gnss_y_m"] = (
                    selected.values.get("gnss_y_m") if is_valid else None
                )
            elif channel == "imu":
                observation["imu_yaw_rate_rad_s"] = (
                    selected.values.get("imu_yaw_rate_rad_s") if is_valid else None
                )
                observation["imu_accel_m_s2"] = (
                    selected.values.get("imu_accel_m_s2") if is_valid else None
                )
            elif channel == "odometry":
                observation["wheel_speed_m_s"] = (
                    selected.values.get("wheel_speed_m_s") if is_valid else None
                )
                observation["wheel_distance_m"] = (
                    selected.values.get("wheel_distance_m") if is_valid else None
                )
            elif channel == "lidar":
                observation["lidar_ranges"] = (
                    json.dumps(selected.values.get("lidar_ranges"))
                    if is_valid
                    else None
                )
            else:
                observation["steering_feedback_rad"] = (
                    selected.values.get("steering_feedback_rad") if is_valid else None
                )
        observation_rows.append(observation)

    t0_scheduled = {
        "gnss": gnss_schedule.at_tick(0),
        "imu": imu_schedule.at_tick(0),
        "odometry": odom_schedule.at_tick(0),
        "lidar": lidar_schedule.at_tick(0),
        "steering_feedback": feedback_schedule.at_tick(0),
    }
    initial_messages = acquire_sensor_batch(
        sensor_pipeline,
        t0_scheduled,
        0.0,
        state,
        state,
        params,
        actual_steering,
        0.0,
        scenario.map_data,
        sensor_config,
        rngs,
        0.0,
    )
    acquisition_rows.extend(
        {
            **message_record(message),
            "episode_id": episode_id,
            "tick": 0,
        }
        for message in initial_messages
    )
    consume_deliveries(0.0, t0_scheduled)
    initially_colliding = swept_collision(state, state, params, scenario.map_data)
    initial_distance = math.hypot(state.x - scenario.goal[0], state.y - scenario.goal[1])
    collision = initially_colliding
    goal_reached = initial_distance <= goal_tolerance_m and not collision
    timeout = False
    controlled_stop = False
    terminal_reason = ""
    pending_stop_reason = ""
    pending_stop_started_s: float | None = None
    if initially_colliding:
        terminal_reason = "initially_invalid"
    elif goal_reached:
        terminal_reason = "goal"
    if terminal_reason:
        truth_rows[-1]["terminal_reason"] = terminal_reason

    step = 0
    while step < steps and terminal_reason == "":
        tick = step + 1
        t_command_issue = step * params.dt_s
        t_application_start = t_command_issue
        t_application_end = t_application_start + params.dt_s

        estimated = (
            State(x=state.x, y=state.y, psi=state.psi, v=state.v)
            if controller_mode == "ideal-state-diagnostic"
            else estimator.state
        )
        command_estimate = estimated
        if controller_mode == "operational" and not estimator.initialized:
            if t_command_issue >= initialization_timeout_s - 1e-12:
                terminal_reason = "initialization_timeout"
                controlled_stop = True
                break
            else:
                pending_stop_reason = "initialization_pending"
            controlled_stop = True
            intended = Control(acceleration=0.0, steering=0.0)
            bounded_steering = 0.0
            bounded_accel = -params.max_braking_m_s2 if state.v > 0 else 0.0
        else:
            stale_essential = []
            if controller_mode == "operational":
                for channel in ("gnss", "odometry"):
                    measurement = last_measurements.get(channel)
                    max_age = effective_max_age_s(
                        channel,
                        sensor_config.get(channel, {}).get("stale_limit_s"),
                        essential_sensor_max_age_s,
                    )
                    if (
                        measurement is None
                        or not measurement_is_usable(
                            valid=measurement.valid,
                            measurement_time_s=measurement.measurement_time_s,
                            arrival_time_s=measurement.arrival_time_s,
                            decision_time_s=t_command_issue,
                            max_age_s=max_age,
                        )
                    ):
                        stale_essential.append(channel)
            if stale_essential:
                controlled_stop = True
                if not pending_stop_reason.startswith("essential_sensor_expired"):
                    pending_stop_started_s = t_command_issue
                pending_stop_reason = "essential_sensor_expired:" + ",".join(stale_essential)
                intended = Control(
                    acceleration=-nominal_config.max_braking_m_s2,
                    steering=0.0,
                )
                bounded_steering = 0.0
                bounded_accel = intended.acceleration
            else:
                controlled_stop = False
                pending_stop_reason = ""
                pending_stop_started_s = None
                pursuit = pure_pursuit_control_result(
                    estimated,
                    list(scenario.waypoints),
                    nominal_config.wheelbase_m,
                    lookahead_m=nominal_config.lookahead_m,
                    max_speed=nominal_config.max_speed_m_s,
                    max_steering=nominal_config.max_steering_rad,
                    max_accel=nominal_config.max_accel_m_s2,
                    max_braking=nominal_config.max_braking_m_s2,
                    speed_gain=nominal_config.speed_gain,
                    route_progress=route_progress,
                )
                intended = pursuit.control
                route_progress = pursuit.projected_progress_m
                bounded_accel = max(
                    -nominal_config.max_braking_m_s2,
                    min(nominal_config.max_accel_m_s2, intended.acceleration),
                )
                bounded_steering = max(
                    -nominal_config.max_steering_rad,
                    min(nominal_config.max_steering_rad, intended.steering),
                )

        bounded_accel = max(-params.max_braking_m_s2, min(params.max_accel_m_s2, bounded_accel))
        bounded_steering = max(-params.max_steering_rad, min(params.max_steering_rad, bounded_steering))
        if controller_mode == "ideal-state-diagnostic":
            intended = Control(acceleration=bounded_accel, steering=bounded_steering)
        previous_steering = actual_steering
        actual_steering = apply_actuator(
            bounded_steering,
            actual_steering,
            params.dt_s,
            params.actuator_tau_s,
            params.max_steering_rad,
            params.max_steering_rate_rad_s,
        )
        applied_control = Control(
            acceleration=bounded_accel,
            steering=actual_steering,
        )

        command_message_ids = dict(last_message_ids)
        last_issued_control = intended
        operational_rows.append(
            {
                "episode_id": episode_id,
                "tick": step,
                "command_issue_time_s": t_command_issue,
                "command_application_start_s": t_application_start,
                "command_application_end_s": t_application_end,
                "estimator_decision_time_s": t_command_issue,
                "message_ids_used": json.dumps(command_message_ids, sort_keys=True),
                "command_estimate_x_m": command_estimate.x,
                "command_estimate_y_m": command_estimate.y,
                "command_estimate_psi_rad": command_estimate.psi,
                "command_estimate_v_m_s": command_estimate.v,
                "intended_accel_m_s2": intended.acceleration,
                "intended_steering_rad": intended.steering,
            }
        )

        previous = state
        state = rk4_step(state, applied_control, params)
        interval_realized_accel = (state.v - previous.v) / params.dt_s
        step_distance = math.hypot(state.x - previous.x, state.y - previous.y)
        distance_since_odom_sample_m += step_distance
        distance_traveled += step_distance
        minimum_clearance = min(
            minimum_clearance,
            swept_minimum_clearance(
                previous,
                state,
                params,
                scenario.map_data,
            ),
        )
        max_velocity = max(max_velocity, abs(state.v))
        max_steering = max(max_steering, abs(actual_steering))
        max_steering_rate = max(
            max_steering_rate,
            abs(actual_steering - previous_steering) / params.dt_s,
        )
        max_acceleration = max(max_acceleration, interval_realized_accel)
        max_braking = max(max_braking, -min(0.0, interval_realized_accel))

        segment_distances = []
        for start, end in zip(scenario.waypoints, scenario.waypoints[1:]):
            dx, dy = end[0] - start[0], end[1] - start[1]
            length_sq = dx * dx + dy * dy
            fraction = (
                0.0
                if length_sq <= 1e-12
                else ((state.x - start[0]) * dx + (state.y - start[1]) * dy) / length_sq
            )
            fraction = max(0.0, min(1.0, fraction))
            closest_x = start[0] + fraction * dx
            closest_y = start[1] + fraction * dy
            segment_distances.append(math.hypot(state.x - closest_x, state.y - closest_y))
        tracking_errors.append(min(segment_distances) if segment_distances else math.nan)

        scheduled_now = {
            "gnss": gnss_schedule.at_tick(tick),
            "imu": imu_schedule.at_tick(tick),
            "odometry": odom_schedule.at_tick(tick),
            "lidar": lidar_schedule.at_tick(tick),
            "steering_feedback": feedback_schedule.at_tick(tick),
        }
        messages = acquire_sensor_batch(
            sensor_pipeline,
            scheduled_now,
            t_application_end,
            state,
            previous,
            params,
            actual_steering,
            interval_realized_accel,
            scenario.map_data,
            sensor_config,
            rngs,
            distance_since_odom_sample_m,
        )
        acquisition_rows.extend(
            {
                **message_record(message),
                "episode_id": episode_id,
                "tick": tick,
            }
            for message in messages
        )
        if scheduled_now["odometry"]:
            distance_since_odom_sample_m = 0.0
        consume_deliveries(t_application_end, scheduled_now)
        record_truth(t_application_end, tick=tick)

        collision = swept_collision(previous, state, params, scenario.map_data)
        final_distance = math.hypot(state.x - scenario.goal[0], state.y - scenario.goal[1])
        if collision:
            terminal_reason = "collision"
        elif final_distance <= goal_tolerance_m:
            goal_reached = True
            terminal_reason = "goal"
        elif (
            pending_stop_reason.startswith("essential_sensor_expired")
            and state.v <= 1e-12
            and pending_stop_started_s is not None
            and t_application_end - pending_stop_started_s >= initialization_timeout_s
        ):
            terminal_reason = pending_stop_reason
            controlled_stop = True
        elif (
            controller_mode == "operational"
            and not estimator.initialized
            and t_application_end >= initialization_timeout_s - 1e-12
        ):
            terminal_reason = "initialization_timeout"
            controlled_stop = True
        step += 1

    if terminal_reason == "":
        timeout = True
        terminal_reason = "timeout"
    final_distance = math.hypot(state.x - scenario.goal[0], state.y - scenario.goal[1])
    simulation_duration = step * params.dt_s
    if truth_rows:
        truth_rows[-1]["terminal_reason"] = terminal_reason

    result = EpisodeResult(
        episode_id=episode_id,
        map_id=scenario.map_id,
        seed=seed,
        collision=collision,
        goal_reached=goal_reached,
        timeout=timeout,
        controlled_stop=controlled_stop,
        steps=step,
        final_distance_m=final_distance,
        distance_traveled_m=distance_traveled,
        minimum_clearance_m=minimum_clearance,
        simulation_duration_s=simulation_duration,
        tracking_rmse_m=float(np.sqrt(np.mean(np.square(tracking_errors))))
        if tracking_errors and all(math.isfinite(error) for error in tracking_errors)
        else math.nan,
        max_velocity_m_s=max_velocity,
        max_steering_rad=max_steering,
        max_steering_rate_rad_s=max_steering_rate,
        max_acceleration_m_s2=max_acceleration,
        max_braking_m_s2=max_braking,
        terminal_reason=terminal_reason,
    )

    truth = pd.DataFrame(truth_rows).reindex(columns=TABLE_FIELDS["truth"])
    truth["terminal_reason"] = truth["terminal_reason"].replace("", None)
    observations = pd.DataFrame(observation_rows).reindex(
        columns=TABLE_FIELDS["observations"]
    )
    clean_acquisition = pd.DataFrame(acquisition_rows)
    clean_acquisition = clean_acquisition.reindex(columns=TABLE_FIELDS["acquisition"])
    operational = pd.DataFrame(operational_rows).reindex(
        columns=TABLE_FIELDS["operational"]
    )

    if export_prefix:
        prefix = Path(export_prefix).resolve()
        prefix.parent.mkdir(parents=True, exist_ok=True)
        artifact_names = [
            str(prefix) + ".csv",
            str(prefix) + ".parquet",
            str(prefix) + ".observations.csv",
            str(prefix) + ".observations.parquet",
            str(prefix) + ".acquisition.csv",
            str(prefix) + ".acquisition.parquet",
            str(prefix) + ".operational.csv",
            str(prefix) + ".operational.parquet",
        ]
        artifact_roles = {
            "truth_csv": artifact_names[0],
            "truth_parquet": artifact_names[1],
            "observations_csv": artifact_names[2],
            "observations_parquet": artifact_names[3],
            "acquisition_csv": artifact_names[4],
            "acquisition_parquet": artifact_names[5],
            "operational_csv": artifact_names[6],
            "operational_parquet": artifact_names[7],
        }
        existing = [name for name in artifact_names if Path(name).exists()]
        if existing:
            raise FileExistsError(
                "Refusing to overwrite existing episode artifacts: " + ", ".join(existing)
            )
        frames = {
            "truth": truth.copy(),
            "observations": observations.copy(),
            "acquisition": clean_acquisition.copy(),
            "operational": operational.copy(),
        }
        for table_name, frame in frames.items():
            for field in arrow_schema(table_name):
                if pa.types.is_int64(field.type):
                    frame[field.name] = pd.array(frame[field.name], dtype="Int64")
            csv_frame = frame.copy()
            if table_name == "acquisition":
                for column in ("values", "units"):
                    csv_frame[column] = csv_frame[column].map(
                        lambda value: json.dumps(
                            json_safe(value),
                            sort_keys=True,
                            separators=(",", ":"),
                            allow_nan=False,
                        )
                    )
            csv_frame.to_csv(
                artifact_roles[f"{table_name}_csv"],
                index=False,
                na_rep="",
            )
            arrow_table = pa.Table.from_pandas(
                frame,
                schema=arrow_schema(table_name),
                preserve_index=False,
                safe=True,
            )
            pq.write_table(arrow_table, artifact_roles[f"{table_name}_parquet"])
        artifact_hashes = {
            name: hashlib.sha256(Path(name).read_bytes()).hexdigest() for name in artifact_names
        }
        metadata = {
            "episode_id": episode_id,
            "scenario_group": scenario_group,
            "config_fingerprint": canonical_fingerprint(fingerprint_payload),
            "map_id": scenario.map_id,
            "seed": seed,
            "schema_version": "milestone-1d/v2",
            "controller_mode": controller_mode,
            "duration_s": duration_s,
            "goal_tolerance_m": goal_tolerance_m,
            "nominal_vehicle_parameters": {
                "wheelbase_m": nominal_config.wheelbase_m,
                "max_steering_rad": nominal_config.max_steering_rad,
                "max_speed_m_s": nominal_config.max_speed_m_s,
                "max_accel_m_s2": nominal_config.max_accel_m_s2,
                "max_braking_m_s2": nominal_config.max_braking_m_s2,
                "lookahead_m": nominal_config.lookahead_m,
                "speed_gain": nominal_config.speed_gain,
            },
            "nominal_config_fingerprint": canonical_fingerprint(nominal_config.__dict__),
            "physical_config_fingerprint": canonical_fingerprint(params.__dict__),
            "heading_prior": fingerprint_payload["heading_prior"],
            "vehicle_parameters": params.__dict__,
            "sensor_parameters": sensor_config,
            "scenario": {
                "start": scenario.start,
                "goal": scenario.goal,
                "waypoints": scenario.waypoints,
                "map_bounds": [
                    scenario.map_data.xmin,
                    scenario.map_data.ymin,
                    scenario.map_data.xmax,
                    scenario.map_data.ymax,
                ],
                "obstacles": [
                    [obstacle.xmin, obstacle.ymin, obstacle.xmax, obstacle.ymax]
                    for obstacle in scenario.map_data.obstacles
                ],
            },
            "result": result.__dict__,
            "artifact_paths": artifact_names,
            "artifact_roles": artifact_roles,
            "table_schemas": {
                name: schema_manifest(name)
                for name in frames
            },
            "artifact_sha256": artifact_hashes,
            "git_commit": subprocess.run(
                ["git", "rev-parse", "HEAD"],
                capture_output=True,
                text=True,
                check=False,
            ).stdout.strip(),
            "git_dirty": bool(
                subprocess.run(
                    ["git", "status", "--porcelain"],
                    capture_output=True,
                    text=True,
                    check=False,
                ).stdout
            ),
            "dependency_versions": {
                "numpy": np.__version__,
                "pandas": pd.__version__,
                "pyarrow": getattr(__import__("pyarrow"), "__version__", "unknown"),
                "python": __import__("platform").python_version(),
            },
        }
        (prefix.with_name(prefix.name + "_manifest.json")).write_text(
            json.dumps(json_safe(metadata), indent=2, allow_nan=False),
            encoding="utf-8",
        )
    return result, truth
