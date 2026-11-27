import math

from secure_robot_navigation.estimation.nominal import NominalObservationEstimator


def test_estimator_initializes_from_observed_pose_and_heading():
    estimator = NominalObservationEstimator()
    state = estimator.initialize_pose(4.0, -2.0, math.pi, 0.0, 0.5)
    assert state.x == 4.0
    assert state.y == -2.0
    assert abs(abs(state.psi) - math.pi) < 1e-12


def test_estimator_gnss_gap_preserves_prediction():
    estimator = NominalObservationEstimator()
    estimator.initialize_pose(0.0, 0.0, 0.0, 0.0, 1.0)
    first = estimator.update(0.05, True, 0.04, 0.0, True, 1.0, True, 0.0)
    gap = estimator.update(0.15, False, None, None, True, 1.0, False, None)
    assert gap.x >= first.x
    assert gap.v == 1.0


def test_estimator_observed_position_change_changes_control():
    from secure_robot_navigation.simulation.tracking import pure_pursuit_control

    estimator = NominalObservationEstimator()
    estimator.initialize_pose(0.0, 0.0, 0.0, 0.0, 0.0)
    first = pure_pursuit_control(estimator.state, [(1.0, 0.0), (2.0, 0.0)], 0.26)
    estimator.update(0.05, True, 0.0, 1.0, False, None, False, None)
    perturbed = pure_pursuit_control(estimator.state, [(1.0, 0.0), (2.0, 0.0)], 0.26)
    assert first.steering != perturbed.steering
