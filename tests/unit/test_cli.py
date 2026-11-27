from secure_robot_navigation.cli import load_vehicle


def test_vehicle_actuator_tau_loaded():
    params = load_vehicle("configs/vehicle.yaml")
    assert params.actuator_tau_s == 0.10
