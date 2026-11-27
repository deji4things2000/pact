import math
from dataclasses import dataclass

import numpy as np

from .environment import Map2D, Rectangle


@dataclass(frozen=True)
class Scenario:
    map_id: str
    map_data: Map2D
    start: tuple[float, float, float, float]
    goal: tuple[float, float]
    waypoints: tuple[tuple[float, float], ...]

    def __post_init__(self) -> None:
        if not all(isinstance(value, (int, float)) for value in (*self.start, *self.goal)):
            raise ValueError("scenario start and goal values must be numeric")
        if not all(math.isfinite(float(value)) for value in (*self.start, *self.goal)):
            raise ValueError("scenario start and goal values must be finite")
        if not self.waypoints:
            raise ValueError("scenario must include a reference path")


def seeded_map(seed: int, corridor: bool = False) -> Map2D:
    rng = np.random.default_rng(seed)
    obstacles: list[Rectangle] = []
    if corridor:
        obstacles = [Rectangle(-8, -1.5, -7, 1.5), Rectangle(7, -1.5, 8, 1.5)]
    else:
        for _ in range(4):
            cx, cy = rng.uniform(-8, 8), rng.uniform(-8, 8)
            if abs(cy) < 1.5:
                cy += 3.0
            size = rng.uniform(0.4, 1.0)
            obstacles.append(Rectangle(cx - size, cy - size, cx + size, cy + size))
    return Map2D(obstacles=tuple(obstacles))


def straight_scenario(seed: int = 42) -> Scenario:
    rng = np.random.default_rng(seed)
    length = float(rng.uniform(6.0, 9.0))
    offset = float(rng.uniform(-0.15, 0.15))
    map_data = Map2D()
    waypoints = tuple((x, offset) for x in np.linspace(1.0, length, 9))
    return Scenario(
        "straight_corridor",
        map_data,
        (0.0, 0.0, 0.0, 0.0),
        (length, offset),
        waypoints,
    )


def curved_scenario(seed: int = 42) -> Scenario:
    rng = np.random.default_rng(seed)
    radius = float(rng.uniform(2.5, 4.0))
    waypoints = tuple(
        (radius * np.sin(angle), radius * (1.0 - np.cos(angle)))
        for angle in np.linspace(0.0, np.pi / 2.0, 12)
    )
    return Scenario(
        f"curved_r{radius:.2f}",
        Map2D(),
        (0.0, 0.0, 0.0, 0.0),
        waypoints[-1],
        waypoints,
    )


def intersection_scenario(seed: int = 42) -> Scenario:
    rng = np.random.default_rng(seed)
    side = float(rng.choice([-1.0, 1.0]))
    waypoints = ((1.0, 0.0), (3.0, 0.0), (4.0, 0.0), (5.0, side), (7.0, side))
    x1, x2 = 3.0, 4.0
    y_low, y_high = sorted((2.0 * side, 3.0 * side))
    return Scenario(
        f"intersection_s{int(side)}",
        Map2D(obstacles=(Rectangle(x1, y_low, x2, y_high),)),
        (0.0, 0.0, 0.0, 0.0),
        (7.0, side),
        waypoints,
    )


def corridor_scenario(seed: int = 42) -> Scenario:
    rng = np.random.default_rng(seed)
    width = float(rng.uniform(1.0, 1.5))
    length = 8.0
    map_data = Map2D(
        obstacles=(
            Rectangle(-1.0, -20.0, length, -width),
            Rectangle(-1.0, width, length, 20.0),
        )
    )
    return Scenario(
        f"narrow_corridor_w{width:.2f}",
        map_data,
        (0.0, 0.0, 0.0, 0.0),
        (length - 1.0, 0.0),
        tuple((x, 0.0) for x in np.linspace(1.0, length - 1.0, 8)),
    )


def obstacle_scenario(seed: int = 42) -> Scenario:
    rng = np.random.default_rng(seed)
    y1 = float(rng.choice([-1.2, 1.2]))
    y2 = -y1
    map_data = Map2D(
        obstacles=(
            Rectangle(2.0, y1 - 0.35, 2.8, y1 + 0.35),
            Rectangle(4.5, y2 - 0.35, 5.3, y2 + 0.35),
        )
    )
    waypoints = ((1.0, 0.0), (2.4, -y1), (4.9, -y2), (7.0, 0.0))
    return Scenario(
        f"static_obstacles_y{y1:+.1f}",
        map_data,
        (0.0, 0.0, 0.0, 0.0),
        (7.0, 0.0),
        waypoints,
    )


SCENARIO_FACTORIES = {
    "straight": straight_scenario,
    "curved": curved_scenario,
    "intersection": intersection_scenario,
    "corridor": corridor_scenario,
    "obstacle": obstacle_scenario,
}


def validate_scenario(scenario: Scenario, max_curvature_m_inv: float) -> None:
    """Reject geometrically invalid or infeasible predefined reference paths."""
    start = scenario.start[:2]
    if not scenario.map_data.contains_boundary(*start) and scenario.map_data.point_in_obstacle(
        *start
    ):
        raise ValueError("scenario start is inside an obstacle")
    if scenario.map_data.contains_boundary(*start):
        raise ValueError("scenario start is outside map bounds")
    goal = scenario.goal
    if scenario.map_data.contains_boundary(*goal):
        raise ValueError("scenario goal is outside map bounds")
    if scenario.map_data.point_in_obstacle(*goal):
        raise ValueError("scenario goal is inside an obstacle")
    previous_heading = scenario.start[2]
    for previous, current in zip(scenario.waypoints, scenario.waypoints[1:]):
        dx, dy = current[0] - previous[0], current[1] - previous[1]
        if math.hypot(dx, dy) <= 1e-9:
            raise ValueError("scenario contains duplicate or degenerate waypoint")
        heading = math.atan2(dy, dx)
        angle_change = (heading - previous_heading + math.pi) % (2 * math.pi) - math.pi
        if abs(angle_change) > math.pi - 1e-12:
            raise ValueError("unsupported route segment turn")
        segment_length = math.hypot(dx, dy)
        curvature = abs(angle_change) / max(segment_length, 1e-9)
        if curvature > max_curvature_m_inv + 1e-9:
            raise ValueError("route segment exceeds maximum curvature")
        previous_heading = heading
