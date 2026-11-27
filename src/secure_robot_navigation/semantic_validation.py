"""Semantic checks shared by production dataset splitting and Parquet review."""

from __future__ import annotations

import json
import math
from collections.abc import Mapping, Sequence

from .data_schema import CHANNELS
from .simulation.sensor_clock import effective_max_age_s, measurement_is_usable

_OBSERVATION_VALUES = {
    "gnss": ("gnss_x_m", "gnss_y_m"),
    "imu": ("imu_yaw_rate_rad_s", "imu_accel_m_s2"),
    "odometry": ("wheel_speed_m_s", "wheel_distance_m"),
    "lidar": ("lidar_ranges",),
    "steering_feedback": ("steering_feedback_rad",),
}
_STATUSES = {"valid", "held", "pending", "dropped", "stale", "not_due"}
_TIME_TOLERANCE_S = 1e-10


def _finite_number(value: object) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(
        float(value)
    )


def _lidar_values(value: object, *, context: str) -> list[object]:
    if isinstance(value, str):
        try:
            value = json.loads(value)
        except json.JSONDecodeError as exc:
            raise ValueError(f"{context} LiDAR range array is invalid JSON") from exc
    if not isinstance(value, list):
        raise TypeError(f"{context} LiDAR range array must be a list")
    return value


def _validate_lidar(
    values: object,
    *,
    expected_rays: int,
    max_range_m: float,
    context: str,
) -> None:
    ranges = _lidar_values(values, context=context)
    if len(ranges) != expected_rays:
        raise ValueError(
            f"{context} LiDAR ray count {len(ranges)} differs from configured {expected_rays}"
        )
    for index, distance in enumerate(ranges):
        if not _finite_number(distance) or not 0.0 <= float(distance) <= max_range_m:
            raise ValueError(
                f"{context} LiDAR range at ray {index} must be finite and within "
                f"[0, {max_range_m}] m"
            )


def _receiver_history(
    channel: str,
    observations: Sequence[Mapping[str, object]],
    acquisitions: Sequence[Mapping[str, object]],
    max_age_s: float | None,
) -> list[dict[str, object]]:
    """Reconstruct deliveries and held selections using the runtime queue policy."""
    delivered_sequences: set[int] = set()
    last_queue_sequence: int | None = None
    last_selected_sequence: int | None = None
    last_usable_delivery_sequence: int | None = None
    previous_decision_time = -math.inf
    results = []

    channel_acquisitions = [
        row for row in acquisitions if row.get("channel") == channel
    ]
    for observation in observations:
        decision_time = float(observation["decision_time_s"])
        newly_arrived = []
        overdue_undelivered = []
        for message in channel_acquisitions:
            sequence = int(message["sequence"])
            measurement_time = float(message["measurement_time_s"])
            arrival_time = float(message["arrival_time_s"])
            if (
                message.get("scheduled") is True
                and message.get("valid") is True
                and measurement_time <= decision_time + _TIME_TOLERANCE_S
                and arrival_time <= decision_time + _TIME_TOLERANCE_S
                and sequence not in delivered_sequences
            ):
                if arrival_time <= previous_decision_time + _TIME_TOLERANCE_S:
                    overdue_undelivered.append(sequence)
                elif sequence > (last_queue_sequence or -1):
                    newly_arrived.append(message)

        if overdue_undelivered:
            raise ValueError(
                f"{channel} receiver history skipped previously available "
                f"sequences {overdue_undelivered}"
            )
        newly_arrived.sort(
            key=lambda item: (float(item["arrival_time_s"]), int(item["sequence"]))
        )
        for message in newly_arrived:
            sequence = int(message["sequence"])
            delivered_sequences.add(sequence)
            last_queue_sequence = sequence

        current = newly_arrived[-1] if newly_arrived else None
        current_usable = False
        if current is not None:
            current_usable = measurement_is_usable(
                valid=True,
                measurement_time_s=float(current["measurement_time_s"]),
                arrival_time_s=float(current["arrival_time_s"]),
                decision_time_s=decision_time,
                max_age_s=max_age_s,
            )
            if current_usable:
                last_selected_sequence = int(current["sequence"])
                last_usable_delivery_sequence = last_selected_sequence

        selected = next(
            (
                message
                for message in channel_acquisitions
                if int(message["sequence"]) == last_selected_sequence
            ),
            None,
        )
        selected_usable = bool(
            selected is not None
            and measurement_is_usable(
                valid=selected.get("valid") is True,
                measurement_time_s=float(selected["measurement_time_s"]),
                arrival_time_s=float(selected["arrival_time_s"]),
                decision_time_s=decision_time,
                max_age_s=max_age_s,
            )
        )
        scheduled_so_far = [
            message
            for message in channel_acquisitions
            if message.get("scheduled") is True
            and float(message["measurement_time_s"])
            <= decision_time + _TIME_TOLERANCE_S
        ]
        latest_scheduled = (
            max(scheduled_so_far, key=lambda item: int(item["sequence"]))
            if scheduled_so_far
            else None
        )
        pending = any(
            message.get("scheduled") is True
            and message.get("valid") is True
            and float(message["measurement_time_s"])
            <= decision_time + _TIME_TOLERANCE_S
            and float(message["arrival_time_s"])
            > decision_time + _TIME_TOLERANCE_S
            and int(message["sequence"]) not in delivered_sequences
            for message in channel_acquisitions
        ) or bool(
            latest_scheduled is not None
            and float(latest_scheduled["arrival_time_s"])
            > decision_time + _TIME_TOLERANCE_S
        )

        if current is not None:
            expected_status = "valid" if current_usable else "stale"
        elif pending:
            expected_status = "pending"
        elif latest_scheduled is not None and (
            last_usable_delivery_sequence is None
            or last_usable_delivery_sequence < int(latest_scheduled["sequence"])
        ):
            expected_status = "dropped"
        elif selected is not None:
            expected_status = "held" if selected_usable else "stale"
        else:
            expected_status = "not_due"

        results.append(
            {
                "received_sequence": (
                    int(current["sequence"]) if current is not None else None
                ),
                "selected_sequence": last_selected_sequence,
                "valid": selected_usable,
                "fresh": current_usable,
                "stale": (selected is not None and not selected_usable)
                or (current is not None and not current_usable),
                "status": expected_status,
            }
        )
        previous_decision_time = decision_time
    return results


def validate_episode_semantics(
    tables: Mapping[str, Sequence[Mapping[str, object]]],
    manifest: Mapping[str, object],
) -> dict[str, object]:
    """Validate lidar, timeline, message-reference, command-time, and receiver semantics."""
    truth = tables["truth"]
    observations = tables["observations"]
    acquisition = tables["acquisition"]
    operational = tables["operational"]
    if not truth:
        raise ValueError("truth table is empty")
    result = manifest.get("result")
    if not isinstance(result, Mapping):
        raise TypeError("episode result metadata is missing")
    steps = result.get("steps")
    if isinstance(steps, bool) or not isinstance(steps, int) or steps < 0:
        raise ValueError("episode result step count is invalid")

    sensor_parameters = manifest.get("sensor_parameters")
    if not isinstance(sensor_parameters, Mapping):
        raise TypeError("sensor configuration is missing for semantic validation")
    lidar_config = sensor_parameters.get("lidar", {})
    if not isinstance(lidar_config, Mapping):
        raise TypeError("LiDAR configuration is malformed for semantic validation")
    rays_value = lidar_config.get("rays", 36)
    max_range_value = lidar_config.get("max_range_m", 8.0)
    if (
        isinstance(rays_value, bool)
        or not isinstance(rays_value, int)
        or rays_value <= 0
        or not _finite_number(max_range_value)
        or float(max_range_value) <= 0.0
    ):
        raise ValueError("LiDAR ray count and maximum range configuration are invalid")
    expected_rays = rays_value
    max_range_m = float(max_range_value)

    lidar_acquisition_scans = 0
    for row in acquisition:
        if row.get("channel") != "lidar" or row.get("valid") is not True:
            continue
        values = row.get("values")
        scan = values.get("lidar_ranges") if isinstance(values, Mapping) else None
        _validate_lidar(
            scan,
            expected_rays=expected_rays,
            max_range_m=max_range_m,
            context="acquisition",
        )
        lidar_acquisition_scans += 1

    lidar_observation_scans = 0
    for row in observations:
        scan = row.get("lidar_ranges")
        if row.get("lidar_valid") is True:
            _validate_lidar(
                scan,
                expected_rays=expected_rays,
                max_range_m=max_range_m,
                context="operational observation",
            )
            lidar_observation_scans += 1
        elif scan is not None:
            raise ValueError("invalid operational LiDAR observation contains range values")

    expected_ticks = list(range(steps + 1))
    observation_ticks = [row.get("tick") for row in observations]
    if observation_ticks != expected_ticks:
        raise ValueError(
            "observation timeline is incomplete: expected one row for every physical tick"
        )
    if len(truth) != steps + 1 or [row.get("tick") for row in truth] != expected_ticks:
        raise ValueError("truth timeline does not align with the completed episode")

    acquisition_by_key: dict[tuple[str, int], Mapping[str, object]] = {}
    acquisition_by_channel: dict[str, list[Mapping[str, object]]] = {
        channel: [] for channel in CHANNELS
    }
    for row in acquisition:
        channel = row.get("channel")
        sequence = row.get("sequence")
        if (
            channel not in CHANNELS
            or isinstance(sequence, bool)
            or not isinstance(sequence, int)
            or sequence < 0
        ):
            raise ValueError("sensor acquisition identity is malformed")
        key = (str(channel), sequence)
        if key in acquisition_by_key:
            raise ValueError("duplicate acquisition channel/sequence key")
        acquisition_by_key[key] = row
        acquisition_by_channel[str(channel)].append(row)
        if row.get("episode_id") != manifest.get("episode_id"):
            raise ValueError("acquisition episode identifier differs from manifest")

    essential_age = sensor_parameters.get("essential_sensor_max_age_s", 0.5)
    if essential_age is not None and not _finite_number(essential_age):
        raise ValueError("essential sensor freshness limit must be finite or null")
    channel_max_ages = {}
    for channel in CHANNELS:
        channel_config = sensor_parameters.get(channel, {})
        if not isinstance(channel_config, Mapping):
            raise TypeError(f"{channel} sensor configuration is malformed")
        channel_limit = channel_config.get("stale_limit_s")
        channel_max_ages[channel] = effective_max_age_s(
            channel,
            channel_limit,
            float(essential_age) if essential_age is not None else None,
        )
        channel_rows = acquisition_by_channel[channel]
        sequences = [row["sequence"] for row in channel_rows]
        if sequences and sequences != list(
            range(sequences[0], sequences[0] + len(sequences))
        ):
            raise ValueError(f"{channel} acquisition sequences are not increasing")
        previous_measurement_time = -math.inf
        for message in channel_rows:
            measurement_time = message.get("measurement_time_s")
            arrival_time = message.get("arrival_time_s")
            tick = message.get("tick")
            if (
                not _finite_number(measurement_time)
                or not _finite_number(arrival_time)
                or isinstance(tick, bool)
                or not isinstance(tick, int)
                or not 0 <= tick < len(truth)
            ):
                raise ValueError(f"{channel} acquisition time or tick is malformed")
            expected_time = truth[tick].get("timestamp_s")
            latency = channel_config.get("latency_s", 0.0)
            if (
                float(measurement_time) < previous_measurement_time - _TIME_TOLERANCE_S
                or not math.isclose(
                    float(measurement_time),
                    float(expected_time),
                    rel_tol=0.0,
                    abs_tol=_TIME_TOLERANCE_S,
                )
                or not _finite_number(latency)
                or not math.isclose(
                    float(arrival_time) - float(measurement_time),
                    float(latency),
                    rel_tol=0.0,
                    abs_tol=_TIME_TOLERANCE_S,
                )
            ):
                raise ValueError(f"{channel} acquisition timing differs from its schedule")
            previous_measurement_time = float(measurement_time)

    sensor_sequence_references = 0
    freshness_rows = 0
    for row in observations:
        for channel in CHANNELS:
            sequence = row.get(f"{channel}_sequence")
            if sequence is None:
                continue
            if isinstance(sequence, bool) or not isinstance(sequence, int):
                raise TypeError(
                    f"sensor sequence identity {channel}_sequence is malformed"
                )
            if (channel, sequence) not in acquisition_by_key:
                raise ValueError(
                    f"observation references unknown acquisition sensor sequence "
                    f"{channel}:{sequence}"
                )
    receiver_history = {
        channel: _receiver_history(
            channel,
            observations,
            acquisition,
            channel_max_ages[channel],
        )
        for channel in CHANNELS
    }
    for observation_index, row in enumerate(observations):
        if row.get("episode_id") != manifest.get("episode_id"):
            raise ValueError("observation episode identifier differs from manifest")
        decision_time = row.get("decision_time_s")
        if not _finite_number(decision_time):
            raise ValueError("observation decision time must be finite")
        if not math.isclose(
            float(decision_time),
            float(truth[row["tick"]]["timestamp_s"]),
            rel_tol=0.0,
            abs_tol=_TIME_TOLERANCE_S,
        ):
            raise ValueError("observation decision time differs from physical tick")
        for channel in CHANNELS:
            expected_history = receiver_history[channel][observation_index]
            if row.get(f"{channel}_received_sequence") != expected_history["received_sequence"]:
                raise ValueError(
                    f"{channel} receiver history has a duplicate, obsolete, or missing "
                    "newly received sequence"
                )
            if row.get(f"{channel}_sequence") != expected_history["selected_sequence"]:
                raise ValueError(
                    f"{channel} selected sequence does not persist receiver history"
                )
            if row.get(f"{channel}_valid") is not expected_history["valid"]:
                raise ValueError(
                    f"{channel} validity contradicts receiver sequence history"
                )
            if row.get(f"{channel}_fresh") is not expected_history["fresh"]:
                raise ValueError(
                    f"{channel} freshness contradicts newly delivered receiver history"
                )
            if row.get(f"{channel}_stale") is not expected_history["stale"]:
                raise ValueError(
                    f"{channel} stale flag contradicts receiver sequence history"
                )
            if row.get(f"{channel}_status") != expected_history["status"]:
                raise ValueError(
                    f"{channel} status contradicts receiver delivery history"
                )
            selected = None
            for identity_field in (
                f"{channel}_sequence",
                f"{channel}_received_sequence",
            ):
                sequence = row.get(identity_field)
                if sequence is None:
                    continue
                if isinstance(sequence, bool) or not isinstance(sequence, int):
                    raise TypeError(
                        f"sensor sequence identity {identity_field} is malformed"
                    )
                message = acquisition_by_key.get((channel, sequence))
                if message is None:
                    raise ValueError(
                        f"observation references unknown acquisition sequence "
                        f"{channel}:{sequence}"
                    )
                sensor_sequence_references += 1
                if (
                    identity_field == f"{channel}_sequence"
                    and not message.get("valid")
                ):
                    raise ValueError(
                        "selected observation sequence references invalid acquisition"
                    )
                arrival_time = message.get("arrival_time_s")
                measurement_time = message.get("measurement_time_s")
                if (
                    not _finite_number(arrival_time)
                    or not _finite_number(measurement_time)
                    or float(arrival_time) > float(decision_time) + _TIME_TOLERANCE_S
                ):
                    raise ValueError(
                        f"observation references a future or malformed sensor sequence {channel}"
                    )
                if (
                    identity_field == f"{channel}_sequence"
                    and not math.isclose(
                        float(row[f"{channel}_measurement_time_s"]),
                        float(measurement_time),
                        rel_tol=0.0,
                        abs_tol=_TIME_TOLERANCE_S,
                    )
                ):
                    raise ValueError(
                        f"selected {channel} sequence timestamps do not match acquisition"
                    )
                if (
                    identity_field == f"{channel}_sequence"
                    and not math.isclose(
                        float(row[f"{channel}_arrival_time_s"]),
                        float(arrival_time),
                        rel_tol=0.0,
                        abs_tol=_TIME_TOLERANCE_S,
                    )
                ):
                    raise ValueError(
                        f"selected {channel} sequence timestamps do not match acquisition"
                    )
                if identity_field == f"{channel}_sequence":
                    selected = message

            valid = row.get(f"{channel}_valid")
            fresh = row.get(f"{channel}_fresh")
            stale = row.get(f"{channel}_stale")
            status = row.get(f"{channel}_status")
            freshness_rows += 1
            if not all(isinstance(flag, bool) for flag in (valid, fresh, stale)):
                raise ValueError(f"{channel} freshness flags must be booleans")
            if status not in _STATUSES:
                raise ValueError(f"{channel} receiver status is invalid")
            if fresh and not valid:
                raise ValueError(f"{channel} freshness flags contradict valid state")
            if stale and (valid or fresh):
                raise ValueError(f"{channel} stale state contradicts valid/fresh flags")
            if status == "valid" and not (valid and fresh and not stale):
                raise ValueError(f"{channel} valid status contradicts freshness flags")
            if status == "held" and not (valid and not fresh and not stale):
                raise ValueError(f"{channel} held status contradicts freshness flags")
            if status == "stale" and not (stale and not valid and not fresh):
                raise ValueError(f"{channel} stale status contradicts freshness flags")
            for time_field in (
                f"{channel}_measurement_time_s",
                f"{channel}_arrival_time_s",
                f"{channel}_age_s",
            ):
                value = row.get(time_field)
                if value is not None and not _finite_number(value):
                    raise ValueError(f"{channel} {time_field} must be finite or null")
            for time_field in (
                f"{channel}_measurement_time_s",
                f"{channel}_arrival_time_s",
            ):
                if (row.get(time_field) is None) != (selected is None):
                    raise ValueError(f"{channel} timestamps do not match selected sequence")
            if row.get(f"{channel}_decision_time_s") is None or not math.isclose(
                float(row[f"{channel}_decision_time_s"]),
                float(decision_time),
                rel_tol=0.0,
                abs_tol=_TIME_TOLERANCE_S,
            ):
                raise ValueError(f"{channel} decision time differs from observation time")
            if selected is None:
                usable = False
            else:
                measurement_time = float(selected["measurement_time_s"])
                arrival_time = float(selected["arrival_time_s"])
                expected_age = float(decision_time) - measurement_time
                age = row.get(f"{channel}_age_s")
                if not _finite_number(age) or not math.isclose(
                    float(age), expected_age, rel_tol=0.0, abs_tol=_TIME_TOLERANCE_S
                ):
                    raise ValueError(f"{channel} observation age is inconsistent")
                usable = measurement_is_usable(
                    valid=selected.get("valid") is True,
                    measurement_time_s=measurement_time,
                    arrival_time_s=arrival_time,
                    decision_time_s=float(decision_time),
                    max_age_s=channel_max_ages[channel],
                )
                if selected.get("valid") is True:
                    values = selected.get("values")
                    if not isinstance(values, Mapping):
                        raise ValueError(f"{channel} acquisition values are malformed")
                    for observation_field in _OBSERVATION_VALUES[channel]:
                        acquisition_field = observation_field
                        expected_value = values.get(acquisition_field)
                        observation_value = row.get(observation_field)
                        if usable and observation_value != expected_value:
                            if observation_field == "lidar_ranges":
                                observation_value = _lidar_values(
                                    observation_value, context="operational observation"
                                )
                            if observation_value != expected_value:
                                raise ValueError(
                                    f"selected {channel} value differs from acquisition"
                                )
            if valid is not usable:
                raise ValueError(f"{channel} validity contradicts acquisition freshness")
            if fresh and (
                row.get(f"{channel}_received_sequence")
                != row.get(f"{channel}_sequence")
            ):
                raise ValueError(f"{channel} fresh sample is not the received sequence")
            for value_field in _OBSERVATION_VALUES[channel]:
                value = row.get(value_field)
                if valid and value is None:
                    raise ValueError(f"{channel} valid observation is missing {value_field}")
                if not valid and value is not None:
                    raise ValueError(f"{channel} invalid observation exposes {value_field}")

    if len(operational) != steps:
        raise ValueError("operational command rows do not cover every physical interval")
    for index, row in enumerate(operational):
        if row.get("episode_id") != manifest.get("episode_id"):
            raise ValueError("operational episode identifier differs from manifest")
        if row.get("tick") != index:
            raise ValueError("operational command ticks do not align with physical intervals")
        start = row.get("command_application_start_s")
        end = row.get("command_application_end_s")
        issue = row.get("command_issue_time_s")
        decision = row.get("estimator_decision_time_s")
        expected_start = truth[index].get("timestamp_s")
        expected_end = truth[index + 1].get("timestamp_s")
        if not all(_finite_number(value) for value in (start, end, issue, decision)):
            raise ValueError("command interval timestamps must be finite")
        if (
            float(end) <= float(start)
            or not math.isclose(float(start), float(expected_start), abs_tol=_TIME_TOLERANCE_S)
            or not math.isclose(float(end), float(expected_end), abs_tol=_TIME_TOLERANCE_S)
            or not math.isclose(float(issue), float(start), abs_tol=_TIME_TOLERANCE_S)
            or not math.isclose(float(decision), float(issue), abs_tol=_TIME_TOLERANCE_S)
        ):
            raise ValueError("command application interval is malformed or misaligned")
        try:
            message_ids = json.loads(row["message_ids_used"])
        except (TypeError, json.JSONDecodeError) as exc:
            raise ValueError("operational message references are malformed") from exc
        if not isinstance(message_ids, Mapping) or set(message_ids) != set(CHANNELS):
            raise ValueError("operational message references do not cover every channel")
        observation = observations[index]
        for channel in CHANNELS:
            selected_sequence = observation.get(f"{channel}_sequence")
            if message_ids[channel] != selected_sequence:
                raise ValueError(
                    f"operational {channel} message reference differs from decision observation"
                )
            if selected_sequence is not None:
                message = acquisition_by_key[(channel, selected_sequence)]
                if float(message["arrival_time_s"]) > float(issue) + _TIME_TOLERANCE_S:
                    raise ValueError(
                        f"operational command references future {channel} acquisition"
                    )
    return {
        "lidar_acquisition_scans": lidar_acquisition_scans,
        "lidar_operational_scans": lidar_observation_scans,
        "observation_rows": len(observations),
        "observation_timeline_complete": True,
        "sensor_sequence_references": sensor_sequence_references,
        "freshness_states_checked": freshness_rows,
        "command_intervals_checked": len(operational),
        "causal_checks_passed": True,
    }
