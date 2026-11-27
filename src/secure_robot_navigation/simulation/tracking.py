import math
from dataclasses import dataclass
from itertools import pairwise

from .ackermann import Control, State


@dataclass(frozen=True)
class ReferencePoint:
    point: tuple[float, float]
    segment_index: int
    path_distance_m: float
    cross_track_m: float


@dataclass(frozen=True)
class PurePursuitResult:
    control: Control
    projected_progress_m: float
    target: tuple[float, float]


def cumulative_distances(waypoints: list[tuple[float, float]]) -> list[float]:
    distances = [0.0]
    for previous, current in pairwise(waypoints):
        distances.append(
            distances[-1] + math.hypot(current[0] - previous[0], current[1] - previous[1])
        )
    return distances


def project_to_reference(
    state: State,
    waypoints: list[tuple[float, float]],
) -> ReferencePoint:
    """Project estimated position onto the forwardmost closest polyline segment."""
    if not waypoints:
        raise ValueError("reference path must contain at least one point")
    if len(waypoints) == 1:
        point = waypoints[0]
        return ReferencePoint(point, 0, 0.0, math.hypot(state.x - point[0], state.y - point[1]))

    cumulative = cumulative_distances(waypoints)
    best: ReferencePoint | None = None
    for index, (start, end) in enumerate(pairwise(waypoints)):
        dx, dy = end[0] - start[0], end[1] - start[1]
        length_squared = dx * dx + dy * dy
        if length_squared <= 1e-12:
            fraction = 0.0
        else:
            fraction = ((state.x - start[0]) * dx + (state.y - start[1]) * dy) / length_squared
            fraction = max(0.0, min(1.0, fraction))
        closest = (start[0] + fraction * dx, start[1] + fraction * dy)
        cross_track = math.hypot(state.x - closest[0], state.y - closest[1])
        path_distance = cumulative[index] + fraction * math.sqrt(length_squared)
        candidate = ReferencePoint(closest, index, path_distance, cross_track)
        if best is None or (cross_track, -path_distance) < (
            best.cross_track_m,
            -best.path_distance_m,
        ):
            best = candidate
    assert best is not None
    return best


def lookahead_target(
    state: State,
    waypoints: list[tuple[float, float]],
    lookahead_m: float,
    previous_path_distance_m: float = 0.0,
) -> tuple[tuple[float, float], float]:
    """Return an interpolated forward lookahead point and monotonic path distance."""
    projection = project_to_reference(state, waypoints)
    cumulative = cumulative_distances(waypoints)
    start_distance = max(previous_path_distance_m, projection.path_distance_m)
    target_distance = min(cumulative[-1], start_distance + lookahead_m)
    if not waypoints:
        return (state.x, state.y), 0.0
    for i, (start, end) in enumerate(pairwise(waypoints)):
        segment_length = math.hypot(end[0] - start[0], end[1] - start[1])
        segment_start = cumulative[i]
        segment_end = cumulative[i + 1]
        if target_distance <= segment_end + 1e-12:
            fraction = (
                0.0
                if segment_length <= 1e-12
                else (target_distance - segment_start) / segment_length
            )
            fraction = max(0.0, min(1.0, fraction))
            point = (
                start[0] + fraction * (end[0] - start[0]),
                start[1] + fraction * (end[1] - start[1]),
            )
            return point, target_distance
    return waypoints[-1], cumulative[-1]


def pure_pursuit_control(
    state: State,
    waypoints: list[tuple[float, float]],
    wheelbase_m: float,
    lookahead_m: float = 0.8,
    max_speed: float = 1.0,
    max_steering: float = 0.52,
    max_accel: float = 1.0,
    max_braking: float = 2.0,
    speed_gain: float = 1.5,
    route_progress: int = 0,
) -> Control:
    return pure_pursuit_control_result(
        state,
        waypoints,
        wheelbase_m,
        lookahead_m,
        max_speed,
        max_steering,
        max_accel,
        max_braking,
        speed_gain,
        route_progress,
    ).control


def pure_pursuit_control_result(
    state: State,
    waypoints: list[tuple[float, float]],
    wheelbase_m: float,
    lookahead_m: float = 0.8,
    max_speed: float = 1.0,
    max_steering: float = 0.52,
    max_accel: float = 1.0,
    max_braking: float = 2.0,
    speed_gain: float = 1.5,
    route_progress: float = 0.0,
) -> PurePursuitResult:
    """Simple nominal bring-up controller; it is not final MPC."""
    if not waypoints:
        return PurePursuitResult(
            Control(acceleration=-max_braking, steering=0.0),
            route_progress,
            (state.x, state.y),
        )
    projection = project_to_reference(state, waypoints)
    current_path_distance = max(route_progress, projection.path_distance_m)
    target, current_path_distance = lookahead_target(
        state,
        waypoints,
        lookahead_m,
        previous_path_distance_m=current_path_distance,
    )
    goal = waypoints[-1]
    goal_distance = math.hypot(goal[0] - state.x, goal[1] - state.y)
    dx, dy = target[0] - state.x, target[1] - state.y
    distance = math.hypot(dx, dy)
    local_y = -math.sin(state.psi) * dx + math.cos(state.psi) * dy
    steering = 0.0
    if distance > 1e-9:
        steering = math.atan2(2.0 * wheelbase_m * local_y, distance * distance)
    steering = max(-max_steering, min(max_steering, steering))
    desired_speed = min(max_speed, max_speed * max(0.0, goal_distance / 1.5))
    desired_speed = min(desired_speed, math.sqrt(max(0.0, 2.0 * max_braking * goal_distance)))
    speed_error = desired_speed - state.v
    acceleration = max(-max_braking, min(max_accel, speed_gain * speed_error))
    control = Control(acceleration=acceleration, steering=steering)
    return PurePursuitResult(control, projection.path_distance_m, target)
