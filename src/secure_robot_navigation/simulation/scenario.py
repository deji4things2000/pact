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
    map_data = Map2D()
    waypoints = tuple((x, 0.0) for x in (1.0, 2.0, 3.0, 4.0, 5.0, 6.0, 7.0, 8.0))
    return Scenario("straight_corridor", map_data, (0.0, 0.0, 0.0, 0.0), (8.0, 0.0), waypoints)
