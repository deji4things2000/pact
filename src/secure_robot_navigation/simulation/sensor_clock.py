import math
from fractions import Fraction


def effective_max_age_s(
    channel: str,
    channel_limit_s: float | None,
    essential_limit_s: float | None,
) -> float | None:
    """Return the strictest configured age limit for an operational sensor."""
    limits = []
    if channel_limit_s is not None:
        limits.append(channel_limit_s)
    if channel in {"gnss", "odometry"} and essential_limit_s is not None:
        limits.append(essential_limit_s)
    if any(
        isinstance(limit, bool)
        or not isinstance(limit, (int, float))
        or limit < 0
        for limit in limits
    ):
        raise ValueError("sensor freshness limits must be nonnegative finite numbers")
    if any(not float(limit) < float("inf") for limit in limits):
        raise ValueError("sensor freshness limits must be finite")
    return min(limits) if limits else None


def measurement_is_usable(
    *,
    valid: bool,
    measurement_time_s: float,
    arrival_time_s: float,
    decision_time_s: float,
    max_age_s: float | None,
) -> bool:
    """Check validity, causal availability, and inclusive freshness at a decision."""
    if not all(
        math.isfinite(value)
        for value in (measurement_time_s, arrival_time_s, decision_time_s)
    ):
        return False
    age_s = decision_time_s - measurement_time_s
    available = measurement_time_s >= 0 and arrival_time_s >= measurement_time_s
    arrived = arrival_time_s <= decision_time_s + 1e-12
    fresh = age_s >= -1e-12 and (
        max_age_s is None or age_s <= max_age_s + 1e-12
    )
    return valid and available and arrived and fresh


class SensorSchedule:
    """Rational measurement schedule quantized to first physics tick at/after due."""

    def __init__(self, rate_hz: float, dt_s: float, include_t0: bool = True) -> None:
        rate = Fraction(str(rate_hz))
        dt = Fraction(str(dt_s))
        if rate <= 0:
            raise ValueError("sensor rate_hz must be positive")
        if dt <= 0:
            raise ValueError("physics dt_s must be positive")
        if rate > Fraction(1, 1) / dt:
            raise ValueError("sensor rate_hz may not exceed the physics sample rate")

        period_ticks = (Fraction(1, 1) / rate) / dt
        self.period_ticks = int(period_ticks) if period_ticks.denominator == 1 else None
        self.rate_hz = rate
        self.dt_s = dt
        self.include_t0 = include_t0
        self.next_due = Fraction(0, 1) if include_t0 else Fraction(1, 1) / rate

    def at_tick(self, tick: int) -> bool:
        tick_time = self.dt_s * tick
        if tick == 0 and self.include_t0:
            self.next_due = Fraction(1, 1) / self.rate_hz
            return True

        if tick == 0:
            return False

        if tick_time < self.next_due:
            return False
        due = tick_time >= self.next_due
        if due:
            self.next_due += Fraction(1, 1) / self.rate_hz
            return True
        return False

    def measurement_time_s(self, tick: int) -> float:
        return float(self.dt_s * tick)

    @property
    def quantization(self) -> str:
        return "commensurate" if self.period_ticks is not None else "first-physics-tick-after-due"
