import math

from .ackermann import State, VehicleParams
from .environment import Map2D


def footprint_corners(state: State, params: VehicleParams) -> list[tuple[float, float]]:
    length, width = params.length_m, params.width_m
    local = [
        (-length / 2, -width / 2),
        (length / 2, -width / 2),
        (length / 2, width / 2),
        (-length / 2, width / 2),
    ]
    c, s = math.cos(state.psi), math.sin(state.psi)
    return [(state.x + c * x - s * y, state.y + s * x + c * y) for x, y in local]


def point_in_obstacle(x: float, y: float, map_data: Map2D) -> bool:
    return map_data.contains_boundary(x, y) or map_data.point_in_obstacle(x, y)


def footprint_collision(state: State, params: VehicleParams, map_data: Map2D) -> bool:
    corners = footprint_corners(state, params)
    for x, y in corners:
        if point_in_obstacle(x, y, map_data):
            return True
    return False


def swept_collision(
    previous: State, current: State, params: VehicleParams, map_data: Map2D, spacing_m: float = 0.05
) -> bool:
    distance = math.hypot(current.x - previous.x, current.y - previous.y)
    steps = max(1, math.ceil(distance / spacing_m))
    for i in range(steps + 1):
        fraction = i / steps
        state = State(
            x=previous.x + (current.x - previous.x) * fraction,
            y=previous.y + (current.y - previous.y) * fraction,
            psi=previous.psi + (current.psi - previous.psi) * fraction,
            v=previous.v + (current.v - previous.v) * fraction,
        )
        if footprint_collision(state, params, map_data):
            return True
    return False
