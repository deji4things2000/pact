from dataclasses import dataclass


@dataclass(frozen=True)
class ActuatorFeedback:
    timestamp_s: float
    steering_rad: float
    acceleration_m_s2: float
    valid: bool = True
