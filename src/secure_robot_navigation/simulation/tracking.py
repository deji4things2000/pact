import math

from .ackermann import Control, State


def pure_pursuit_control(
    state: State,
    waypoints: list[tuple[float, float]],
    wheelbase_m: float,
    lookahead_m: float = 0.8,
    max_speed: float = 1.0,
    max_steering: float = 0.52,
) -> Control:
    """Simple nominal bring-up controller; it is not final MPC."""
    if not waypoints:
        return Control(acceleration=-1.0, steering=0.0)
    target = waypoints[0]
    for candidate in waypoints:
        if math.hypot(candidate[0] - state.x, candidate[1] - state.y) >= lookahead_m:
            target = candidate
            break
    dx, dy = target[0] - state.x, target[1] - state.y
    distance = math.hypot(dx, dy)
    local_x = math.cos(state.psi) * dx + math.sin(state.psi) * dy
    local_y = -math.sin(state.psi) * dx + math.cos(state.psi) * dy
    steering = 0.0
    if abs(local_x) > 1e-9:
        steering = math.atan2(2.0 * wheelbase_m * local_y, lookahead_m * lookahead_m)
    steering = max(-max_steering, min(max_steering, steering))
    speed_error = min(max_speed, max_speed * 0.35 * distance) - state.v
    acceleration = max(-2.0, min(1.0, 1.5 * speed_error))
    return Control(acceleration=acceleration, steering=steering)
