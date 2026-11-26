import math
from dataclasses import dataclass


def wrap_angle(angle: float) -> float:
    return (angle + math.pi) % (2.0 * math.pi) - math.pi


@dataclass(frozen=True)
class State:
    x: float = 0.0
    y: float = 0.0
    psi: float = 0.0
    v: float = 0.0


@dataclass(frozen=True)
class Control:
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
    actuator_tau_s: float = 0.0

    def __post_init__(self) -> None:
        if self.wheelbase_m <= 0:
            raise ValueError("wheelbase_m must be positive")
        if self.dt_s <= 0:
            raise ValueError("dt_s must be positive")
        if self.max_steering_rad <= 0:
            raise ValueError("max_steering_rad must be positive")
        if self.max_steering_rate_rad_s < 0:
            raise ValueError("max_steering_rate_rad_s must be nonnegative")
        if self.max_speed_m_s < 0:
            raise ValueError("max_speed_m_s must be nonnegative")
        if self.max_accel_m_s2 < 0 or self.max_braking_m_s2 < 0:
            raise ValueError("acceleration and braking limits must be nonnegative")
        if self.actuator_tau_s < 0:
            raise ValueError("actuator_tau_s must be nonnegative")

    @property
    def minimum_turn_radius_m(self) -> float:
        return self.wheelbase_m / math.tan(self.max_steering_rad)


def clamp(value: float, lower: float, upper: float) -> float:
    return max(lower, min(upper, value))


def bounded_control(
    control: Control, state: State, params: VehicleParams, current_steering: float = 0.0
) -> tuple[Control, float]:
    acceleration = clamp(control.acceleration, -params.max_braking_m_s2, params.max_accel_m_s2)
    steering_limit = params.max_steering_rad
    steering_change_limit = params.max_steering_rate_rad_s * params.dt_s
    steering = clamp(control.steering, -steering_limit, steering_limit)
    steering = clamp(
        steering, current_steering - steering_change_limit, current_steering + steering_change_limit
    )
    return Control(acceleration=acceleration, steering=steering), steering


def bicycle_rhs(
    state: State, control: Control, wheelbase_m: float
) -> tuple[float, float, float, float]:
    return (
        state.v * math.cos(state.psi),
        state.v * math.sin(state.psi),
        state.v / wheelbase_m * math.tan(control.steering),
        control.acceleration,
    )


def rk4_step(state: State, control: Control, params: VehicleParams) -> State:
    dt = params.dt_s
    k1 = bicycle_rhs(state, control, params.wheelbase_m)
    k2 = bicycle_rhs(
        State(
            state.x + 0.5 * dt * k1[0],
            state.y + 0.5 * dt * k1[1],
            state.psi + 0.5 * dt * k1[2],
            state.v + 0.5 * dt * k1[3],
        ),
        control,
        params.wheelbase_m,
    )
    k3 = bicycle_rhs(
        State(
            state.x + 0.5 * dt * k2[0],
            state.y + 0.5 * dt * k2[1],
            state.psi + 0.5 * dt * k2[2],
            state.v + 0.5 * dt * k2[3],
        ),
        control,
        params.wheelbase_m,
    )
    k4 = bicycle_rhs(
        State(
            state.x + dt * k3[0], state.y + dt * k3[1], state.psi + dt * k3[2], state.v + dt * k3[3]
        ),
        control,
        params.wheelbase_m,
    )
    x = state.x + dt / 6 * (k1[0] + 2 * k2[0] + 2 * k3[0] + k4[0])
    y = state.y + dt / 6 * (k1[1] + 2 * k2[1] + 2 * k3[1] + k4[1])
    psi = wrap_angle(state.psi + dt / 6 * (k1[2] + 2 * k2[2] + 2 * k3[2] + k4[2]))
    v = clamp(state.v + dt / 6 * (k1[3] + 2 * k2[3] + 2 * k3[3] + k4[3]), 0.0, params.max_speed_m_s)
    return State(x=x, y=y, psi=psi, v=v)
