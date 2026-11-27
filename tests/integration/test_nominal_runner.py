from secure_robot_navigation.simulation.ackermann import VehicleParams
from secure_robot_navigation.simulation.runner import run_episode
from secure_robot_navigation.simulation.scenario import straight_scenario


def test_reproducible_nominal_episode(tmp_path):
    params = VehicleParams()
    first, frame1 = run_episode(
        straight_scenario(42), params, 42, duration_s=5, export_prefix=tmp_path / "run"
    )
    second, frame2 = run_episode(straight_scenario(42), params, 42, duration_s=5)
    assert frame1.equals(frame2)
    assert first == second
    assert (tmp_path / "run.csv").is_file()
    assert (tmp_path / "run.parquet").is_file()


def test_rejects_nonintegral_horizon(tmp_path):
    params = VehicleParams()
    try:
        run_episode(
            straight_scenario(42),
            params,
            42,
            duration_s=0.075,
            export_prefix=tmp_path / "invalid",
        )
        raise AssertionError("nonintegral horizon accepted")
    except ValueError:
        pass
