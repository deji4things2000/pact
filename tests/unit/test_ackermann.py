import math

from secure_robot_navigation.simulation.ackermann import (
    Control,
    State,
    VehicleParams,
    apply_actuator,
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
    assert abs(steering) == params.max_steering_rad


def test_braking_through_zero_does_not_go_negative():
    params = VehicleParams(dt_s=0.05, max_braking_m_s2=2.0)
    next_state = rk4_step(State(v=0.1), Control(acceleration=-2.0), params)
    assert next_state.v == 0.0
    assert 0.0 <= next_state.x <= 0.005


def test_acceleration_through_maximum_respects_saturation():
    params = VehicleParams(dt_s=0.05, max_speed_m_s=1.0)
    next_state = rk4_step(State(x=0.0, v=0.99), Control(acceleration=1.0), params)
    assert next_state.v == 1.0
    assert abs(next_state.x - 0.04995) < 1e-6


def test_parameter_validation_rejects_nan_and_bad_dimensions():
    try:
        VehicleParams(wheelbase_m=float("nan"))
        raise AssertionError("nan wheelbase accepted")
    except ValueError:
        pass


def test_actuator_tau_zero_is_instantaneous_with_rate_limit():
    actual = apply_actuator(0.3, 0.0, 0.05, 0.0, 0.52, 1.0)
    assert abs(actual - 0.05) < 1e-12


def test_actuator_first_order_response():
    actual = apply_actuator(0.2, 0.0, 0.05, 0.1, 0.52, 10.0)
    expected = 0.2 * (-math.expm1(-0.05 / 0.1))
    assert abs(actual - expected) < 1e-12


def test_actuator_small_tau_never_overshoots():
    actual = apply_actuator(0.01, 0.0, 0.05, 0.01, 0.52, 1.0)
    assert 0.0 <= actual <= 0.01


def test_full_command_actuator_chain_returns_half_rad_step():
    params = VehicleParams(
        dt_s=0.05,
        actuator_tau_s=0.10,
        max_steering_rad=0.52,
        max_steering_rate_rad_s=1.0,
    )
    bounded, _ = bounded_control(Control(steering=0.30), State(), params, 0.0)
    actual = apply_actuator(
        bounded.steering,
        0.0,
        params.dt_s,
        params.actuator_tau_s,
        params.max_steering_rad,
        params.max_steering_rate_rad_s,
    )
    assert abs(actual - 0.05) < 1e-12
    try:
        VehicleParams(length_m=0)
        raise AssertionError("zero length accepted")
    except ValueError:
        pass
