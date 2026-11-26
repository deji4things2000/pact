from dataclasses import dataclass

import numpy as np


@dataclass(frozen=True)
class OdometryConfig:
    rate_hz: float = 20.0
    speed_noise_std_m_s: float = 0.02


def sample_odometry(
    speed: float,
    distance: float,
    timestamp_s: float,
    rng: np.random.Generator,
    config: OdometryConfig,
) -> dict[str, float | bool]:
    return {
        "timestamp_s": timestamp_s,
        "valid": True,
        "wheel_speed_m_s": speed + rng.normal(0.0, config.speed_noise_std_m_s),
        "wheel_distance_m": distance,
    }
