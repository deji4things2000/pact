from secure_robot_navigation.simulation.ackermann import State
from secure_robot_navigation.simulation.tracking import (
    lookahead_target,
    project_to_reference,
)


def test_sparse_waypoint_projection_uses_segment():
    state = State(x=0.5, y=0.5)
    projection = project_to_reference(state, [(0.0, 0.0), (2.0, 0.0)])
    assert abs(projection.point[0] - 0.5) < 1e-12
    assert abs(projection.point[1]) < 1e-12
    assert abs(projection.cross_track_m - 0.5) < 1e-12


def test_waypoint_behind_robot_cannot_reset_progress():
    state = State(x=3.0, y=0.0)
    target, distance = lookahead_target(
        state,
        [(0.0, 0.0), (1.0, 0.0), (2.0, 0.0), (3.0, 0.0)],
        lookahead_m=0.8,
        previous_path_distance_m=2.0,
    )
    assert distance >= 2.0
    assert target[0] >= 3.0


def test_interpolated_lookahead_sparsity():
    state = State(x=0.0, y=0.0)
    target, distance = lookahead_target(
        state,
        [(0.0, 0.0), (10.0, 0.0)],
        lookahead_m=2.5,
    )
    assert abs(target[0] - 2.5) < 1e-12
    assert abs(distance - 2.5) < 1e-12
