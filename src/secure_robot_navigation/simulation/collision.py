import math

from .ackermann import State, VehicleParams
from .environment import Map2D


def footprint_corners(state: State, params: VehicleParams) -> list[tuple[float, float]]:
    width = params.width_m
    xmin = -params.rear_overhang_m
    xmax = params.wheelbase_m + params.front_overhang_m
    local = [
        (xmin, -width / 2),
        (xmax, -width / 2),
        (xmax, width / 2),
        (xmin, width / 2),
    ]
    c, s = math.cos(state.psi), math.sin(state.psi)
    return [(state.x + c * x - s * y, state.y + s * x + c * y) for x, y in local]


def point_in_obstacle(x: float, y: float, map_data: Map2D) -> bool:
    return map_data.contains_boundary(x, y) or map_data.point_in_obstacle(x, y)


def footprint_collision(state: State, params: VehicleParams, map_data: Map2D) -> bool:
    vehicle = footprint_corners(state, params)
    for obstacle in map_data.obstacles:
        obstacle_corners = [
            (obstacle.xmin, obstacle.ymin),
            (obstacle.xmax, obstacle.ymin),
            (obstacle.xmax, obstacle.ymax),
            (obstacle.xmin, obstacle.ymax),
        ]
        if polygons_intersect(vehicle, obstacle_corners):
            return True
    for x, y in vehicle:
        if map_data.contains_boundary(x, y):
            return True
    return False


def _projection(
    axis: tuple[float, float], polygon: list[tuple[float, float]]
) -> tuple[float, float]:
    values = [point[0] * axis[0] + point[1] * axis[1] for point in polygon]
    return min(values), max(values)


def polygons_intersect(
    polygon_a: list[tuple[float, float]],
    polygon_b: list[tuple[float, float]],
    epsilon: float = 1e-9,
) -> bool:
    """Convex-polygon intersection using the Separating Axis Theorem."""
    for polygon in (polygon_a, polygon_b):
        for i, point in enumerate(polygon):
            nxt = polygon[(i + 1) % len(polygon)]
            edge_x, edge_y = nxt[0] - point[0], nxt[1] - point[1]
            axis = (-edge_y, edge_x)
            norm = math.hypot(axis[0], axis[1])
            if norm <= epsilon:
                continue
            axis = (axis[0] / norm, axis[1] / norm)
            amin, amax = _projection(axis, polygon_a)
            bmin, bmax = _projection(axis, polygon_b)
            if amax < bmin - epsilon or bmax < amin - epsilon:
                return False
    return True


def minimum_obstacle_clearance(
    state: State,
    params: VehicleParams,
    map_data: Map2D,
) -> float:
    """Minimum edge distance to obstacles; 0.0 indicates contact/intersection."""
    vehicle = footprint_corners(state, params)
    clearance = float("inf")

    def point_segment_distance(
        point: tuple[float, float], a: tuple[float, float], b: tuple[float, float]
    ) -> float:
        ab = (b[0] - a[0], b[1] - a[1])
        ap = (point[0] - a[0], point[1] - a[1])
        denom = ab[0] * ab[0] + ab[1] * ab[1]
        t = 0.0 if denom == 0 else clamp((ap[0] * ab[0] + ap[1] * ab[1]) / denom, 0.0, 1.0)
        closest = (a[0] + t * ab[0], a[1] + t * ab[1])
        return math.hypot(point[0] - closest[0], point[1] - closest[1])

    def clamp(value: float, lower: float, upper: float) -> float:
        return max(lower, min(upper, value))

    vehicle_edges = [(vehicle[i], vehicle[(i + 1) % 4]) for i in range(4)]
    for obstacle in map_data.obstacles:
        corners = [
            (obstacle.xmin, obstacle.ymin),
            (obstacle.xmax, obstacle.ymin),
            (obstacle.xmax, obstacle.ymax),
            (obstacle.xmin, obstacle.ymax),
        ]
        obstacle_edges = [(corners[i], corners[(i + 1) % 4]) for i in range(4)]
        if polygons_intersect(vehicle, corners):
            return 0.0
        for va, vb in vehicle_edges:
            for oa, ob in obstacle_edges:
                clearance = min(
                    clearance,
                    point_segment_distance(va, oa, ob),
                    point_segment_distance(vb, oa, ob),
                    point_segment_distance(oa, va, vb),
                    point_segment_distance(ob, va, vb),
                )
    return clearance


def swept_collision(
    previous: State,
    current: State,
    params: VehicleParams,
    map_data: Map2D,
    spacing_m: float = 0.05,
) -> bool:
    """Sampled sweep over translation and shortest wrapped heading interpolation."""
    distance = math.hypot(current.x - previous.x, current.y - previous.y)
    heading_delta = (current.psi - previous.psi + math.pi) % (2 * math.pi) - math.pi
    corner_radius = math.hypot(
        max(params.rear_overhang_m, params.wheelbase_m + params.front_overhang_m),
        params.width_m / 2,
    )
    rotation_distance = abs(heading_delta) * corner_radius
    steps = max(1, math.ceil((distance + rotation_distance) / spacing_m))
    for i in range(steps + 1):
        fraction = i / steps
        state = State(
            x=previous.x + (current.x - previous.x) * fraction,
            y=previous.y + (current.y - previous.y) * fraction,
            psi=(previous.psi + heading_delta * fraction + math.pi) % (2 * math.pi) - math.pi,
            v=previous.v + (current.v - previous.v) * fraction,
        )
        if footprint_collision(state, params, map_data):
            return True
    return False


def swept_minimum_clearance(
    previous: State,
    current: State,
    params: VehicleParams,
    map_data: Map2D,
    spacing_m: float = 0.05,
) -> float:
    """Minimum clearance over the same sampled translation/rotation sweep."""
    distance = math.hypot(current.x - previous.x, current.y - previous.y)
    corner_radius = math.hypot(
        max(params.rear_overhang_m, params.wheelbase_m + params.front_overhang_m),
        params.width_m / 2,
    )
    heading_delta = (current.psi - previous.psi + math.pi) % (2 * math.pi) - math.pi
    steps = max(
        1,
        math.ceil((distance + abs(heading_delta) * corner_radius) / spacing_m),
    )
    minimum = float("inf")
    for i in range(steps + 1):
        fraction = i / steps
        state = State(
            x=previous.x + (current.x - previous.x) * fraction,
            y=previous.y + (current.y - previous.y) * fraction,
            psi=(previous.psi + heading_delta * fraction + math.pi) % (2 * math.pi) - math.pi,
            v=previous.v + (current.v - previous.v) * fraction,
        )
        minimum = min(minimum, minimum_obstacle_clearance(state, params, map_data))
    return minimum
