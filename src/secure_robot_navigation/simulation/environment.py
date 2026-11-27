import math
from dataclasses import dataclass


@dataclass(frozen=True)
class Rectangle:
    xmin: float
    ymin: float
    xmax: float
    ymax: float

    def __post_init__(self) -> None:
        values = (self.xmin, self.ymin, self.xmax, self.ymax)
        if not all(math.isfinite(float(value)) for value in values):
            raise ValueError("rectangle bounds must be finite")
        if self.xmax <= self.xmin or self.ymax <= self.ymin:
            raise ValueError("rectangle bounds must have positive area")


@dataclass(frozen=True)
class Map2D:
    xmin: float = -20.0
    ymin: float = -20.0
    xmax: float = 20.0
    ymax: float = 20.0
    obstacles: tuple[Rectangle, ...] = ()

    def __post_init__(self) -> None:
        values = (self.xmin, self.ymin, self.xmax, self.ymax)
        if not all(math.isfinite(float(value)) for value in values):
            raise ValueError("map bounds must be finite")
        if self.xmax <= self.xmin or self.ymax <= self.ymin:
            raise ValueError("map bounds must have positive area")

    def contains_boundary(self, x: float, y: float) -> bool:
        return not (self.xmin <= x <= self.xmax and self.ymin <= y <= self.ymax)

    def point_in_obstacle(self, x: float, y: float) -> bool:
        return any(o.xmin <= x <= o.xmax and o.ymin <= y <= o.ymax for o in self.obstacles)


def _orientation(a: tuple[float, float], b: tuple[float, float], c: tuple[float, float]) -> float:
    return (b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0])


def segments_intersect(
    a: tuple[float, float], b: tuple[float, float], c: tuple[float, float], d: tuple[float, float]
) -> bool:
    def on_segment(p, q, r):
        return min(p[0], r[0]) <= q[0] <= max(p[0], r[0]) and min(p[1], r[1]) <= q[1] <= max(
            p[1], r[1]
        )

    o1, o2, o3, o4 = (
        _orientation(a, b, c),
        _orientation(a, b, d),
        _orientation(c, d, a),
        _orientation(c, d, b),
    )
    if (o1 > 0 and o2 < 0 or o1 < 0 and o2 > 0) and (o3 > 0 and o4 < 0 or o3 < 0 and o4 > 0):
        return True
    return (
        (o1 == 0 and on_segment(a, c, b))
        or (o2 == 0 and on_segment(a, d, b))
        or (o3 == 0 and on_segment(c, a, d))
        or (o4 == 0 and on_segment(c, b, d))
    )


def raycast(
    origin_x: float, origin_y: float, angle: float, max_range: float, map_data: Map2D
) -> float:
    dx, dy = math.cos(angle), math.sin(angle)
    closest = max_range
    segments: list[tuple[tuple[float, float], tuple[float, float]]] = []
    for o in map_data.obstacles:
        corners = [(o.xmin, o.ymin), (o.xmax, o.ymin), (o.xmax, o.ymax), (o.xmin, o.ymax)]
        segments += [(corners[i], corners[(i + 1) % 4]) for i in range(4)]
    boundaries = [
        ((map_data.xmin, map_data.ymin), (map_data.xmax, map_data.ymin)),
        ((map_data.xmax, map_data.ymin), (map_data.xmax, map_data.ymax)),
        ((map_data.xmax, map_data.ymax), (map_data.xmin, map_data.ymax)),
        ((map_data.xmin, map_data.ymax), (map_data.xmin, map_data.ymin)),
    ]
    segments += boundaries
    for c, d in segments:
        sx, sy = d[0] - c[0], d[1] - c[1]
        qx, qy = c[0] - origin_x, c[1] - origin_y
        denom = dx * sy - dy * sx
        if abs(denom) < 1e-12:
            continue
        t = (qx * sy - qy * sx) / denom
        u = (qx * dy - qy * dx) / denom
        if t >= 0 and -1e-9 <= u <= 1.0 + 1e-9:
            distance = t
            if 0 <= distance < closest:
                closest = distance
    return closest
