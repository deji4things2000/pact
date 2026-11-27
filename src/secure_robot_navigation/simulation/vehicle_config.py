import math
from dataclasses import dataclass


@dataclass(frozen=True)
class NominalVehicleConfig:
    wheelbase_m: float = 0.26
    max_steering_rad: float = math.radians(30.0)
    max_speed_m_s: float = 1.0
    max_accel_m_s2: float = 1.0
    max_braking_m_s2: float = 2.0
    lookahead_m: float = 0.8
    speed_gain: float = 1.5

    def __post_init__(self) -> None:
        values = (
            self.wheelbase_m,
            self.max_steering_rad,
            self.max_speed_m_s,
            self.max_accel_m_s2,
            self.max_braking_m_s2,
            self.lookahead_m,
            self.speed_gain,
        )
        if not all(math.isfinite(float(value)) for value in values):
            raise ValueError("nominal vehicle values must be finite")
        if self.wheelbase_m <= 0:
            raise ValueError("nominal wheelbase_m must be positive")
        if not 0 < self.max_steering_rad < math.pi / 2:
            raise ValueError("nominal max_steering_rad must be in (0, pi/2)")
        if self.max_speed_m_s < 0:
            raise ValueError("nominal max_speed_m_s must be nonnegative")
        if self.max_accel_m_s2 < 0 or self.max_braking_m_s2 < 0:
            raise ValueError("nominal acceleration/braking limits must be nonnegative")
