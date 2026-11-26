from secure_robot_navigation.simulation.environment import Map2D, Rectangle, raycast


def test_raycast_perpendicular_wall():
    wall = Rectangle(5, -1, 5.2, 1)
    result = raycast(0, 0, 0, 10, Map2D(obstacles=(wall,)))
    assert abs(result - 5) < 1e-6


def test_raycast_miss():
    wall = Rectangle(5, -1, 5.2, -0.5)
    result = raycast(0, 0, 0, 10, Map2D(obstacles=(wall,)))
    assert result == 10
