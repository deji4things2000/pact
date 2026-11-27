from secure_robot_navigation.simulation.sensor_clock import SensorSchedule


def count_samples(rate_hz: float, duration_s: float, dt_s: float = 0.05) -> tuple[list[float], str]:
    schedule = SensorSchedule(rate_hz, dt_s, include_t0=False)
    ticks = range(1, int(duration_s / dt_s) + 1)
    times = [schedule.measurement_time_s(tick) for tick in ticks if schedule.at_tick(tick)]
    return times, schedule.quantization


def test_10hz_exact_count():
    times, quantization = count_samples(10.0, 20.0)
    assert len(times) == 200
    assert times[0] == 0.1
    assert times[-1] == 20.0
    assert quantization == "commensurate"


def test_20hz_exact_count():
    times, quantization = count_samples(20.0, 20.0)
    assert len(times) == 400
    assert times[0] == 0.05
    assert times[-1] == 20.0
    assert quantization == "commensurate"


def test_7hz_is_quantized_after_due():
    times, quantization = count_samples(7.0, 1.0)
    assert quantization == "first-physics-tick-after-due"
    assert len(times) == 7
    assert all(time == 0.0 or time > 0 for time in times)


def test_sensor_rate_above_physics_is_rejected():
    try:
        SensorSchedule(21.0, 0.05)
        raise AssertionError("unsupported sensor rate accepted")
    except ValueError:
        pass
