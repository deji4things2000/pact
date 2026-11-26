from secure_robot_navigation.simulation.ackermann import State, VehicleParams
from secure_robot_navigation.simulation.collision import footprint_collision, swept_collision
from secure_robot_navigation.simulation.environment import Map2D, Rectangle


def test_goal_and_obstacle_separate():
    params = VehicleParams()
    obstacle_map = Map2D(obstacles=(Rectangle(0.1, -1, 1, 1),))
    assert footprint_collision(State(x=0.5, y=0), params, obstacle_map)
    assert not footprint_collision(State(x=-5, y=0), params, obstacle_map)


def test_sweep_detects_fast_corner_crossing():
    params = VehicleParams(length_m=0.2, width_m=0.2)
    map_data = Map2D(obstacles=(Rectangle(0.45, -1, 0.55, 1),))
    assert swept_collision(State(x=0, y=0), State(x=1, y=0), params, map_data)
