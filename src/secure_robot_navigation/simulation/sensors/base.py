from dataclasses import dataclass


@dataclass(frozen=True)
class Observation:
    timestamp_s: float
    valid: bool
    values: dict[str, float]
