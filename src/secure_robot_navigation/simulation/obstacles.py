from .environment import Rectangle


def rectangular_obstacle(x: float, y: float, length: float, width: float) -> Rectangle:
    return Rectangle(x - length / 2, y - width / 2, x + length / 2, y + width / 2)
