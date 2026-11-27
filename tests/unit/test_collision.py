from secure_robot_navigation.simulation.ackermann import State, VehicleParams
from secure_robot_navigation.simulation.collision import footprint_collision, swept_collision
from secure_robot_navigation.simulation.environment import Map2D, Rectangle


def test_goal_and_obstacle_separate():
    params = VehicleParams()
    obstacle_map = Map2D(obstacles=(Rectangle(0.1, -1, 1, 1),))
    assert footprint_collision(State(x=0.5, y=0), params, obstacle_map)
    assert not footprint_collision(State(x=-5, y=0), params, obstacle_map)


def test_sweep_detects_fast_corner_crossing():
    params = VehicleParams(
        wheelbase_m=0.1,
        length_m=0.2,
        width_m=0.2,
        rear_overhang_m=0.05,
        front_overhang_m=0.05,
    )
    map_data = Map2D(obstacles=(Rectangle(0.45, -1, 0.55, 1),))
    assert swept_collision(State(x=0, y=0), State(x=1, y=0), params, map_data)


def test_obstacle_completely_inside_footprint():
    params = VehicleParams(
        wheelbase_m=1.0,
        length_m=2.0,
        width_m=2.0,
        rear_overhang_m=0.5,
        front_overhang_m=0.5,
    )
    map_data = Map2D(obstacles=(Rectangle(0.1, -0.1, 0.2, 0.1),))
    assert footprint_collision(State(x=0, y=0), params, map_data)


def test_vehicle_completely_inside_obstacle():
    params = VehicleParams(
        wheelbase_m=0.1,
        length_m=0.2,
        width_m=0.2,
        rear_overhang_m=0.05,
        front_overhang_m=0.05,
    )
    map_data = Map2D(obstacles=(Rectangle(-1, -1, 1, 1),))
    assert footprint_collision(State(x=0, y=0), params, map_data)


def test_boundary_collision():
    params = VehicleParams(
        wheelbase_m=0.1,
        length_m=0.2,
        width_m=0.2,
        rear_overhang_m=0.05,
        front_overhang_m=0.05,
    )
    map_data = Map2D(xmin=-1, xmax=1, ymin=-1, ymax=1)
    assert footprint_collision(State(x=0.95, y=0), params, map_data)
