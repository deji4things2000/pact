import math

from secure_robot_navigation.simulation.ackermann import (
    Control,
    State,
    VehicleParams,
    bounded_control,
    rk4_step,
)


def test_straight_line_analytical():
    params = VehicleParams(dt_s=0.1, max_speed_m_s=2)
    state = rk4_step(State(v=1), Control(acceleration=0), params)
    assert abs(state.x - 0.1) < 1e-9
    assert abs(state.y) < 1e-9


def test_constant_curvature():
    params = VehicleParams(dt_s=0.01)
    state = State()
    control = Control(acceleration=0.0, steering=math.radians(20))
    state = rk4_step(State(v=1.0), control, params)
    expected_psi = params.dt_s / params.wheelbase_m * math.tan(control.steering)
    assert abs(state.psi - expected_psi) < 1e-3


def test_stationary_state():
    params = VehicleParams()
    state = State(x=1, y=-2, psi=0.3, v=0)
    next_state = rk4_step(state, Control(), params)
    assert abs(next_state.x - state.x) < 1e-12
    assert abs(next_state.y - state.y) < 1e-12
    assert abs(next_state.psi - state.psi) < 1e-12


def test_control_limits_and_steering_rate():
    params = VehicleParams()
    bounded, steering = bounded_control(
        Control(acceleration=99, steering=99), State(v=0), params, current_steering=0
    )
    assert bounded.acceleration == params.max_accel_m_s2
    assert abs(bounded.steering) <= params.max_steering_rad
    assert abs(steering) <= params.max_steering_rate_rad_s * params.dt_s
