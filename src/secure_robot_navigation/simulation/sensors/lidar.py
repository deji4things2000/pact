import math

import numpy as np

from ..ackermann import State
from ..environment import Map2D, raycast


def sample_lidar(
    state: State,
    timestamp_s: float,
    map_data: Map2D,
    rng: np.random.Generator,
    rays: int = 36,
    max_range_m: float = 8.0,
    noise_std_m: float = 0.02,
) -> dict[str, object]:
    ranges = []
    for i in range(rays):
        angle = state.psi + 2 * math.pi * i / rays
        value = raycast(state.x, state.y, angle, max_range_m, map_data)
        ranges.append(max(0.0, min(max_range_m, value + rng.normal(0.0, noise_std_m))))
    return {
        "timestamp_s": timestamp_s,
        "valid": True,
        "lidar_ranges": np.asarray(ranges, dtype=np.float32),
    }
