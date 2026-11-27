import math

import numpy as np

from secure_robot_navigation.simulation.ackermann import State
from secure_robot_navigation.simulation.environment import Map2D, Rectangle
from secure_robot_navigation.simulation.obstacles import rectangular_obstacle
from secure_robot_navigation.simulation.scenario import (
    SCENARIO_FACTORIES,
    seeded_map,
    validate_scenario,
)
from secure_robot_navigation.simulation.sensors.gnss import GNSSConfig, sample_gnss
from secure_robot_navigation.simulation.sensors.imu import IMUConfig, sample_imu
from secure_robot_navigation.simulation.sensors.lidar import sample_lidar
from secure_robot_navigation.simulation.sensors.odometry import OdometryConfig, sample_odometry
from secure_robot_navigation.simulation.vehicle_config import NominalVehicleConfig


def test_nominal_config_validation_and_defaults():
    config = NominalVehicleConfig()
    assert config.wheelbase_m == 0.26
    for kwargs in (
        {"wheelbase_m": 0},
        {"max_steering_rad": math.pi},
        {"max_speed_m_s": -1},
        {"lookahead_m": float("nan")},
    ):
        try:
            NominalVehicleConfig(**kwargs)
            raise AssertionError("invalid nominal config accepted")
        except ValueError:
            pass


def test_all_scenario_factories_are_valid():
    for factory in SCENARIO_FACTORIES.values():
        scenario = factory(300)
        validate_scenario(scenario, math.tan(math.radians(30)) / 0.26)
        assert scenario.start[0] == 0.0
        assert scenario.goal != (0.0, 0.0)


def test_seeded_map_variations_and_corridor():
    assert seeded_map(300).obstacles
    assert len(seeded_map(300, corridor=True).obstacles) == 2
    assert seeded_map(300).obstacles != seeded_map(301).obstacles


def test_map_and_rectangle_validation():
    for args in (
        (float("nan"), 0, 1, 1),
        (1, 0, 0, 1),
    ):
        try:
            Rectangle(*args)
            raise AssertionError("invalid rectangle accepted")
        except ValueError:
            pass
    try:
        Map2D(xmin=1, xmax=-1)
        raise AssertionError("invalid map accepted")
    except ValueError:
        pass


def test_rectangular_obstacle_helper():
    obstacle = rectangular_obstacle(2, 3, 1, 0.5)
    assert obstacle.xmin == 1.5
    assert obstacle.ymax == 3.25


def test_imu_odometry_and_lidar_acquisition():
    rng = np.random.default_rng(123)
    imu = sample_imu(0.1, 0.2, 0.05, rng, IMUConfig())
    odometry = sample_odometry(0.8, 0.04, 0.05, rng, OdometryConfig())
    lidar = sample_lidar(State(), 0.05, Map2D(), rng)
    gnss = sample_gnss(1.0, 2.0, 0.05, rng, GNSSConfig())
    assert imu["valid"] and odometry["valid"]
    assert lidar["valid"] and lidar["lidar_ranges"].shape == (36,)
    assert gnss["valid"]
