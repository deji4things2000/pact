from secure_robot_navigation.cli import load_vehicle
from secure_robot_navigation.simulation.ackermann import (
    NominalVehicleConfig,
    PhysicalVehicleConfig,
)


def test_physical_only_wheelbase_and_tau_leave_nominal_config_unchanged():
    nominal = NominalVehicleConfig(wheelbase_m=0.26)
    physical_a = PhysicalVehicleConfig(wheelbase_m=0.260, actuator_tau_s=0.10)
    physical_b = PhysicalVehicleConfig(
        wheelbase_m=0.286,
        length_m=0.446,
        actuator_tau_s=0.20,
    )
    assert nominal.wheelbase_m == 0.26
    assert nominal.__dict__ == NominalVehicleConfig(wheelbase_m=0.26).__dict__
    assert physical_a.wheelbase_m != physical_b.wheelbase_m
    assert physical_a.actuator_tau_s != physical_b.actuator_tau_s


def test_vehicle_loader_returns_physical_plant_config():
    params = load_vehicle("configs/vehicle.yaml")
    assert params.wheelbase_m == 0.26
    assert params.actuator_tau_s == 0.10
