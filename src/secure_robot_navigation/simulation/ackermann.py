import math
from dataclasses import dataclass

from .vehicle_config import NominalVehicleConfig

__all__ = ["NominalVehicleConfig"]


def wrap_angle(angle: float) -> float:
    """Wrap heading to the principal interval [-pi, pi]."""
    return (angle + math.pi) % (2.0 * math.pi) - math.pi


@dataclass(frozen=True)
class State:
    """Rear-axle reference frame state [x_m, y_m, psi_rad, v_m_s]."""

    x: float = 0.0
    y: float = 0.0
    psi: float = 0.0
    v: float = 0.0


@dataclass(frozen=True)
class Control:
    """Physical command [acceleration_m_s2, steering_rad]."""

    acceleration: float = 0.0
    steering: float = 0.0


@dataclass(frozen=True)
class VehicleParams:
    wheelbase_m: float = 0.26
    dt_s: float = 0.05
    max_steering_rad: float = math.radians(30.0)
    max_steering_rate_rad_s: float = 1.0
    max_speed_m_s: float = 1.0
    max_accel_m_s2: float = 1.0
    max_braking_m_s2: float = 2.0
    length_m: float = 0.42
    width_m: float = 0.30
    rear_overhang_m: float = 0.08
    front_overhang_m: float = 0.08
    actuator_tau_s: float = 0.0

    def __post_init__(self) -> None:
        finite_values = (
            self.wheelbase_m,
            self.dt_s,
            self.max_steering_rad,
            self.max_steering_rate_rad_s,
            self.max_speed_m_s,
            self.max_accel_m_s2,
            self.max_braking_m_s2,
            self.length_m,
            self.width_m,
            self.rear_overhang_m,
            self.front_overhang_m,
            self.actuator_tau_s,
        )
        if not all(math.isfinite(float(value)) for value in finite_values):
            raise ValueError("vehicle parameters must be finite")
        if self.wheelbase_m <= 0:
            raise ValueError("wheelbase_m must be positive")
        if self.dt_s <= 0:
            raise ValueError("dt_s must be positive")
        if not 0 < self.max_steering_rad < math.pi / 2:
            raise ValueError("max_steering_rad must be in (0, pi/2)")
        if self.max_steering_rate_rad_s < 0:
            raise ValueError("max_steering_rate_rad_s must be nonnegative")
        if self.max_speed_m_s < 0:
            raise ValueError("max_speed_m_s must be nonnegative")
        if self.max_accel_m_s2 < 0 or self.max_braking_m_s2 < 0:
            raise ValueError("acceleration and braking limits must be nonnegative")
        if self.length_m <= 0 or self.width_m <= 0:
            raise ValueError("vehicle dimensions must be positive")
        if self.rear_overhang_m < 0 or self.front_overhang_m < 0:
            raise ValueError("vehicle overhangs must be nonnegative")
        if self.actuator_tau_s < 0:
            raise ValueError("actuator_tau_s must be nonnegative")
        physical_length = self.rear_overhang_m + self.wheelbase_m + self.front_overhang_m
        if not math.isclose(physical_length, self.length_m, rel_tol=0.0, abs_tol=1e-9):
            raise ValueError("length_m must equal rear_overhang_m + wheelbase_m + front_overhang_m")

    @property
    def minimum_turn_radius_m(self) -> float:
        """Minimum geometric turn radius for the rear-axle bicycle model."""
        return self.wheelbase_m / math.tan(self.max_steering_rad)


@dataclass(frozen=True)
class PhysicalVehicleConfig(VehicleParams):
    """Typed physical plant configuration."""


def clamp(value: float, lower: float, upper: float) -> float:
    return max(lower, min(upper, value))


def bounded_control(
    control: Control,
    state: State,
    params: VehicleParams,
    current_steering: float = 0.0,
) -> tuple[Control, float]:
    acceleration = clamp(
        control.acceleration,
        -params.max_braking_m_s2,
        params.max_accel_m_s2,
    )
    steering = clamp(control.steering, -params.max_steering_rad, params.max_steering_rad)
    # Steering rate is a plant/actuator constraint, applied once by apply_actuator.
    return Control(acceleration=acceleration, steering=steering), steering


def apply_actuator(
    bounded_target: float,
    actual_steering: float,
    dt_s: float,
    tau_s: float,
    max_steering_rad: float,
    max_steering_rate_rad_s: float,
) -> float:
    """Exact exponential actuator response, followed by angle and rate constraints."""
    target = clamp(bounded_target, -max_steering_rad, max_steering_rad)
    rate_limit = max_steering_rate_rad_s * dt_s
    if tau_s == 0.0:
        actual = target
    else:
        actual = actual_steering + (target - actual_steering) * (-math.expm1(-dt_s / tau_s))
    actual = clamp(actual, -max_steering_rad, max_steering_rad)
    return clamp(actual, actual_steering - rate_limit, actual_steering + rate_limit)


def bicycle_rhs(
    state: State,
    control: Control,
    wheelbase_m: float,
) -> tuple[float, float, float, float]:
    return (
        state.v * math.cos(state.psi),
        state.v * math.sin(state.psi),
        state.v / wheelbase_m * math.tan(control.steering),
        control.acceleration,
    )


def rk4_step(state: State, control: Control, params: VehicleParams) -> State:
    """RK4 with piecewise velocity saturation at zero and max speed."""
    remaining = params.dt_s
    current = state
    active_control = control

    while remaining > 1e-12:
        acceleration = active_control.acceleration
        boundary_times: list[float] = [remaining]
        if acceleration > 0 and current.v < params.max_speed_m_s:
            boundary_times.append((params.max_speed_m_s - current.v) / acceleration)
        if acceleration < 0 and current.v > 0:
            boundary_times.append(current.v / -acceleration)
        dt = max(0.0, min(boundary_times))

        k1 = bicycle_rhs(current, active_control, params.wheelbase_m)
        k2_state = State(
            current.x + 0.5 * dt * k1[0],
            current.y + 0.5 * dt * k1[1],
            current.psi + 0.5 * dt * k1[2],
            clamp(current.v + 0.5 * dt * k1[3], 0.0, params.max_speed_m_s),
        )
        k2 = bicycle_rhs(k2_state, active_control, params.wheelbase_m)
        k3_state = State(
            current.x + 0.5 * dt * k2[0],
            current.y + 0.5 * dt * k2[1],
            current.psi + 0.5 * dt * k2[2],
            clamp(current.v + 0.5 * dt * k2[3], 0.0, params.max_speed_m_s),
        )
        k3 = bicycle_rhs(k3_state, active_control, params.wheelbase_m)
        k4_state = State(
            current.x + dt * k3[0],
            current.y + dt * k3[1],
            current.psi + dt * k3[2],
            clamp(current.v + dt * k3[3], 0.0, params.max_speed_m_s),
        )
        k4 = bicycle_rhs(k4_state, active_control, params.wheelbase_m)

        x = current.x + dt / 6 * (k1[0] + 2 * k2[0] + 2 * k3[0] + k4[0])
        y = current.y + dt / 6 * (k1[1] + 2 * k2[1] + 2 * k3[1] + k4[1])
        psi = wrap_angle(current.psi + dt / 6 * (k1[2] + 2 * k2[2] + 2 * k3[2] + k4[2]))
        v = clamp(current.v + dt * acceleration, 0.0, params.max_speed_m_s)
        current = State(x=x, y=y, psi=psi, v=v)
        remaining -= dt

        if abs(v) <= 1e-12 or abs(v - params.max_speed_m_s) <= 1e-12:
            active_control = Control(acceleration=0.0, steering=active_control.steering)

    return State(
        x=current.x,
        y=current.y,
        psi=wrap_angle(current.psi),
        v=clamp(current.v, 0.0, params.max_speed_m_s),
    )
