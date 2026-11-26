from dataclasses import dataclass

import numpy as np


@dataclass(frozen=True)
class GNSSConfig:
    rate_hz: float = 10.0
    noise_std_m: float = 0.03


def sample_gnss(
    x: float, y: float, timestamp_s: float, rng: np.random.Generator, config: GNSSConfig
) -> dict[str, float | bool]:
    return {
        "timestamp_s": timestamp_s,
        "valid": True,
        "gnss_x_m": x + rng.normal(0.0, config.noise_std_m),
        "gnss_y_m": y + rng.normal(0.0, config.noise_std_m),
    }
