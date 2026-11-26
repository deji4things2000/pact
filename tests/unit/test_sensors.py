import numpy as np

from secure_robot_navigation.simulation.sensors.gnss import GNSSConfig, sample_gnss
from secure_robot_navigation.simulation.sensors.imu import IMUConfig


def test_sensor_sampling_is_reproducible():
    a = sample_gnss(1, 2, 0.1, np.random.default_rng(7), GNSSConfig())
    b = sample_gnss(1, 2, 0.1, np.random.default_rng(7), GNSSConfig())
    assert a == b


def test_sensor_rates_are_configuration_data():
    assert GNSSConfig(rate_hz=10).rate_hz == 10
    assert IMUConfig(rate_hz=50).rate_hz == 50
