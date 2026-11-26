from dataclasses import dataclass

import numpy as np


@dataclass(frozen=True)
class IMUConfig:
    rate_hz: float = 20.0
    yaw_rate_noise_std_rad_s: float = 0.01
    accel_noise_std_m_s2: float = 0.05


def sample_imu(
    yaw_rate: float,
    acceleration: float,
    timestamp_s: float,
    rng: np.random.Generator,
    config: IMUConfig,
) -> dict[str, float | bool]:
    return {
        "timestamp_s": timestamp_s,
        "valid": True,
        "imu_yaw_rate_rad_s": yaw_rate + rng.normal(0.0, config.yaw_rate_noise_std_rad_s),
        "imu_accel_m_s2": acceleration + rng.normal(0.0, config.accel_noise_std_m_s2),
    }
