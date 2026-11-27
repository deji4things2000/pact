import math
from collections.abc import Mapping
from dataclasses import dataclass
from types import MappingProxyType
from typing import Any

from .ackermann import State, VehicleParams
from .environment import raycast
from .sensor_clock import effective_max_age_s

CHANNELS = ("gnss", "imu", "odometry", "lidar", "steering_feedback")

_CHANNEL_SETTINGS = {
    "gnss": {
        "rate_hz",
        "noise_std_m",
        "bias_m",
        "dropout_probability",
        "latency_s",
        "stale_limit_s",
    },
    "imu": {
        "rate_hz",
        "yaw_rate_noise_std_rad_s",
        "accel_noise_std_m_s2",
        "yaw_rate_bias_rad_s",
        "accel_bias_m_s2",
        "dropout_probability",
        "latency_s",
        "stale_limit_s",
    },
    "odometry": {
        "rate_hz",
        "speed_noise_std_m_s",
        "speed_bias_m_s",
        "steering_noise_std_rad",
        "steering_bias_rad",
        "distance_noise_std_m",
        "distance_bias_m",
        "dropout_probability",
        "latency_s",
        "stale_limit_s",
    },
    "lidar": {
        "rate_hz",
        "rays",
        "max_range_m",
        "noise_std_m",
        "dropout_probability",
        "latency_s",
        "stale_limit_s",
    },
    "steering_feedback": {
        "rate_hz",
        "noise_std_rad",
        "bias_rad",
        "dropout_probability",
        "latency_s",
        "stale_limit_s",
    },
}


def _immutable(value: Any) -> Any:
    if isinstance(value, dict):
        return MappingProxyType({key: _immutable(item) for key, item in value.items()})
    if isinstance(value, list):
        return tuple(_immutable(item) for item in value)
    if isinstance(value, tuple):
        return tuple(_immutable(item) for item in value)
    return value


def message_record(message: "SensorAcquisitionMessage | DeliveredSensorMessage") -> dict:
    """Return a detached, serialization-friendly audit record."""
    record = {
        key: getattr(message, key)
        for key in message.__dataclass_fields__
    }
    record["values"] = _mutable(record["values"])
    record["units"] = dict(record["units"])
    if isinstance(message, SensorAcquisitionMessage):
        record["status"] = message.status
    return record


def _mutable(value: Any) -> Any:
    if isinstance(value, Mapping):
        return {key: _mutable(item) for key, item in value.items()}
    if isinstance(value, tuple):
        return [_mutable(item) for item in value]
    return value


@dataclass(frozen=True)
class SensorAcquisitionMessage:
    """Immutable clean sensor acquisition."""

    channel: str
    sequence: int
    measurement_time_s: float
    arrival_time_s: float
    valid: bool
    values: Mapping[str, Any]
    units: Mapping[str, str]
    scheduled: bool
    dropped: bool

    @property
    def status(self) -> str:
        if not self.scheduled:
            return "not_due"
        return "dropped" if self.dropped else "acquired"

    def __post_init__(self) -> None:
        if not self.channel or self.sequence <= 0:
            raise ValueError("sensor messages require a channel and positive sequence")
        if not math.isfinite(self.measurement_time_s) or self.measurement_time_s < 0:
            raise ValueError("measurement_time_s must be finite and nonnegative")
        if not math.isfinite(self.arrival_time_s) or self.arrival_time_s < self.measurement_time_s:
            raise ValueError("arrival_time_s must be finite and no earlier than measurement time")
        object.__setattr__(self, "values", _immutable(dict(self.values)))
        object.__setattr__(self, "units", _immutable(dict(self.units)))


@dataclass(frozen=True)
class DeliveredSensorMessage:
    """Receiver-observable causal delivery."""

    channel: str
    sequence: int
    measurement_time_s: float
    arrival_time_s: float
    decision_time_s: float
    valid: bool
    values: Mapping[str, Any]
    units: Mapping[str, str]
    age_s: float
    stale: bool

    def __post_init__(self) -> None:
        object.__setattr__(self, "values", _immutable(dict(self.values)))
        object.__setattr__(self, "units", _immutable(dict(self.units)))


class SensorDeliveryQueue:
    """FIFO deterministic local queue for benign latency and stale filtering."""

    def __init__(self, channel: str, latency_s: float = 0.0, stale_limit_s: float | None = None):
        if latency_s < 0:
            raise ValueError("latency_s must be nonnegative")
        if stale_limit_s is not None and stale_limit_s < 0:
            raise ValueError("stale_limit_s must be nonnegative")
        self.channel = channel
        self.latency_s = latency_s
        self.stale_limit_s = stale_limit_s
        self._queue: list[SensorAcquisitionMessage] = []
        self._last_sequence: int | None = None
        self._highest_enqueued_sequence: int | None = None
        self.rejected_messages = 0

    def enqueue(self, message: SensorAcquisitionMessage) -> None:
        if message.channel != self.channel:
            raise ValueError(f"message channel {message.channel!r} does not match {self.channel!r}")
        if self._highest_enqueued_sequence is not None and (
            message.sequence <= self._highest_enqueued_sequence
        ):
            self.rejected_messages += 1
            return
        if self._queue and message.measurement_time_s < self._queue[-1].measurement_time_s:
            raise ValueError("sensor measurement timestamps must be monotonic by sequence")
        self._highest_enqueued_sequence = message.sequence
        self._queue.append(message)
        self._queue.sort(key=lambda item: (item.arrival_time_s, item.sequence))

    def deliver_available(self, decision_time_s: float) -> list[DeliveredSensorMessage]:
        if not math.isfinite(decision_time_s) or decision_time_s < 0:
            raise ValueError("decision_time_s must be finite and nonnegative")
        ready: list[DeliveredSensorMessage] = []
        while self._queue and self._queue[0].arrival_time_s <= decision_time_s + 1e-12:
            message = self._queue.pop(0)
            if self._last_sequence is not None and message.sequence <= self._last_sequence:
                self.rejected_messages += 1
                continue
            self._last_sequence = message.sequence
            age = max(0.0, decision_time_s - message.measurement_time_s)
            stale = self.stale_limit_s is not None and age > self.stale_limit_s
            ready.append(
                DeliveredSensorMessage(
                    channel=message.channel,
                    sequence=message.sequence,
                    measurement_time_s=message.measurement_time_s,
                    arrival_time_s=message.arrival_time_s,
                    decision_time_s=decision_time_s,
                    valid=message.valid and not stale,
                    values=message.values,
                    units=message.units,
                    age_s=age,
                    stale=stale,
                )
            )
        return ready

    def deliver(self, decision_time_s: float) -> DeliveredSensorMessage | None:
        ready = self.deliver_available(decision_time_s)
        return ready[-1] if ready else None


@dataclass
class SensorPipelineState:
    queues: dict[str, SensorDeliveryQueue]
    sequences: dict[str, int]


def make_sensor_pipeline(sensor_config: dict) -> SensorPipelineState:
    queues = {}
    sequences = {}
    essential_limit_config = sensor_config.get("essential_sensor_max_age_s", 0.5)
    default_stale_limit = (
        None if essential_limit_config is None else float(essential_limit_config)
    )
    if default_stale_limit is not None and (
        not math.isfinite(default_stale_limit) or default_stale_limit <= 0
    ):
        raise ValueError("essential_sensor_max_age_s must be positive and finite or null")
    for channel in CHANNELS:
        config = sensor_config.get(channel, {})
        unsupported = set(config) - _CHANNEL_SETTINGS[channel]
        if unsupported:
            raise ValueError(f"unsupported {channel} sensor settings: {sorted(unsupported)}")
        dropout = float(config.get("dropout_probability", 0.0))
        if not math.isfinite(dropout) or not 0 <= dropout <= 1:
            raise ValueError(f"{channel}.dropout_probability must be in [0, 1]")
        latency = float(config.get("latency_s", 0.0))
        stale = config.get("stale_limit_s")
        channel_limit = None if stale is None else float(stale)
        stale_limit = effective_max_age_s(channel, channel_limit, default_stale_limit)
        if not math.isfinite(latency) or latency < 0:
            raise ValueError(f"{channel}.latency_s must be finite and nonnegative")
        if stale_limit is not None and (not math.isfinite(stale_limit) or stale_limit < 0):
            raise ValueError(f"{channel}.stale_limit_s must be finite and nonnegative")
        if "rays" in config and (
            isinstance(config["rays"], bool)
            or int(config["rays"]) != config["rays"]
            or int(config["rays"]) <= 0
        ):
            raise ValueError("lidar.rays must be a positive integer")
        for setting, value in config.items():
            if setting in {"rate_hz", "rays", "dropout_probability"}:
                continue
            numeric = float(value)
            if not math.isfinite(numeric):
                raise ValueError(f"{channel}.{setting} must be finite")
            if "noise_std" in setting and numeric < 0:
                raise ValueError(f"{channel}.{setting} must be nonnegative")
        if "max_range_m" in config and float(config["max_range_m"]) <= 0:
            raise ValueError("lidar.max_range_m must be positive")
        queues[channel] = SensorDeliveryQueue(channel, latency, stale_limit)
        sequences[channel] = 0
    return SensorPipelineState(queues=queues, sequences=sequences)


def acquire_message(
    pipeline: SensorPipelineState,
    channel: str,
    measurement_time_s: float,
    scheduled: bool,
    valid: bool,
    values: dict,
    units: dict,
) -> SensorAcquisitionMessage:
    pipeline.sequences[channel] += 1
    queue = pipeline.queues[channel]
    message = SensorAcquisitionMessage(
        channel=channel,
        sequence=pipeline.sequences[channel],
        measurement_time_s=measurement_time_s,
        arrival_time_s=measurement_time_s + queue.latency_s,
        valid=valid,
        values=dict(values),
        units=dict(units),
        scheduled=scheduled,
        dropped=scheduled and not valid,
    )
    if scheduled and valid:
        queue.enqueue(message)
    return message


def acquire_sensor_batch(
    pipeline: SensorPipelineState,
    schedules: Mapping[str, bool],
    measurement_time_s: float,
    state: State,
    previous_state: State,
    physical: VehicleParams,
    actual_steering_rad: float,
    realized_accel_m_s2: float,
    scenario_map,
    sensor_config: dict,
    rngs: Mapping[str, Any],
    wheel_distance_m: float,
) -> list[SensorAcquisitionMessage]:
    """Apply the same per-channel sampling/noise/dropout path at every simulation tick."""
    configs = {channel: sensor_config.get(channel, {}) for channel in CHANNELS}
    scheduled = {channel: bool(schedules.get(channel, False)) for channel in CHANNELS}
    valid = {
        channel: scheduled[channel]
        and rngs[channel].random() >= float(configs[channel].get("dropout_probability", 0.0))
        for channel in CHANNELS
    }

    gnss = configs["gnss"]
    imu = configs["imu"]
    odometry = configs["odometry"]
    lidar = configs["lidar"]
    feedback = configs["steering_feedback"]
    values: dict[str, dict[str, Any]] = {channel: {} for channel in CHANNELS}
    values["gnss"] = {
        "gnss_x_m": (
            state.x + rngs["gnss"].normal(0.0, float(gnss.get("noise_std_m", 0.03)))
            + float(gnss.get("bias_m", 0.0))
            if valid["gnss"]
            else None
        ),
        "gnss_y_m": (
            state.y + rngs["gnss"].normal(0.0, float(gnss.get("noise_std_m", 0.03)))
            + float(gnss.get("bias_m", 0.0))
            if valid["gnss"]
            else None
        ),
    }
    physical_yaw_rate = (
        state.v / physical.wheelbase_m * math.tan(actual_steering_rad)
    )
    values["imu"] = {
        "imu_yaw_rate_rad_s": (
            physical_yaw_rate
            + rngs["imu"].normal(0.0, float(imu.get("yaw_rate_noise_std_rad_s", 0.01)))
            + float(imu.get("yaw_rate_bias_rad_s", 0.0))
            if valid["imu"]
            else None
        ),
        "imu_accel_m_s2": (
            realized_accel_m_s2
            + rngs["imu"].normal(0.0, float(imu.get("accel_noise_std_m_s2", 0.05)))
            + float(imu.get("accel_bias_m_s2", 0.0))
            if valid["imu"]
            else None
        ),
    }
    values["odometry"] = {
        "wheel_speed_m_s": (
            state.v
            + rngs["odometry"].normal(0.0, float(odometry.get("speed_noise_std_m_s", 0.02)))
            + float(odometry.get("speed_bias_m_s", 0.0))
            if valid["odometry"]
            else None
        ),
        "wheel_distance_m": (
            wheel_distance_m
            + rngs["odometry"].normal(0.0, float(odometry.get("distance_noise_std_m", 0.0)))
            + float(odometry.get("distance_bias_m", 0.0))
            if valid["odometry"]
            else None
        ),
        "odometry_steering_rad": (
            actual_steering_rad
            + rngs["odometry"].normal(0.0, float(odometry.get("steering_noise_std_rad", 0.0)))
            + float(odometry.get("steering_bias_rad", 0.0))
            if valid["odometry"]
            else None
        ),
    }
    if valid["lidar"]:
        ray_count = int(lidar.get("rays", 36))
        maximum_range = float(lidar.get("max_range_m", 8.0))
        values["lidar"]["lidar_ranges"] = tuple(
            max(
                0.0,
                min(
                    maximum_range,
                    raycast(
                        state.x,
                        state.y,
                        state.psi + 2.0 * math.pi * index / ray_count,
                        maximum_range,
                        scenario_map,
                    )
                    + rngs["lidar"].normal(0.0, float(lidar.get("noise_std_m", 0.02))),
                ),
            )
            for index in range(ray_count)
        )
    else:
        values["lidar"]["lidar_ranges"] = None
    values["steering_feedback"] = {
        "steering_feedback_rad": (
            actual_steering_rad
            + rngs["steering_feedback"].normal(
                0.0, float(feedback.get("noise_std_rad", 0.0))
            )
            + float(feedback.get("bias_rad", 0.0))
            if valid["steering_feedback"]
            else None
        )
    }
    units = {
        "gnss": {"gnss_x_m": "m", "gnss_y_m": "m"},
        "imu": {"imu_yaw_rate_rad_s": "rad/s", "imu_accel_m_s2": "m/s2"},
        "odometry": {
            "wheel_speed_m_s": "m/s",
            "wheel_distance_m": "m",
            "odometry_steering_rad": "rad",
        },
        "lidar": {"lidar_ranges": "m"},
        "steering_feedback": {"steering_feedback_rad": "rad"},
    }
    return [
        acquire_message(
            pipeline,
            channel,
            measurement_time_s,
            scheduled[channel],
            valid[channel],
            values[channel],
            units[channel],
        )
        for channel in CHANNELS
    ]
