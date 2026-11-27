import json

from secure_robot_navigation.cli import load_nominal_vehicle, load_vehicle
from secure_robot_navigation.config import load_yaml
from secure_robot_navigation.simulation.runner import run_episode
from secure_robot_navigation.simulation.scenario import curved_scenario


def test_controller_spy_uses_identical_nominal_wheelbase_for_physical_mismatch(monkeypatch):
    import secure_robot_navigation.simulation.runner as runner_module

    calls = []
    original = runner_module.pure_pursuit_control_result

    def spy(state, waypoints, wheelbase_m, *args, **kwargs):
        calls.append(wheelbase_m)
        return original(state, waypoints, wheelbase_m, *args, **kwargs)

    monkeypatch.setattr(runner_module, "pure_pursuit_control_result", spy)
    nominal = load_nominal_vehicle("configs/vehicle.yaml")
    sensors = load_yaml("configs/sensors.yaml")
    run_episode(
        curved_scenario(300),
        load_vehicle("configs/vehicle.yaml"),
        300,
        duration_s=0.1,
        sensor_config=sensors,
        nominal_config=nominal,
    )
    physical_data = load_yaml("configs/vehicle.yaml")
    physical_data["wheelbase_m"] = 0.286
    physical_data["length_m"] = 0.446
    mismatch = __import__(
        "secure_robot_navigation.simulation.ackermann", fromlist=["VehicleParams"]
    ).VehicleParams(**{**physical_data, "actuator_tau_s": 0.20})
    run_episode(
        curved_scenario(300),
        mismatch,
        300,
        duration_s=0.1,
        sensor_config=sensors,
        nominal_config=nominal,
    )
    assert calls
    assert set(calls) == {0.26}


def test_latency_changes_real_arrival_and_startup_recovers_causally(tmp_path):
    sensors = load_yaml("configs/sensors.yaml")
    sensors["gnss"]["latency_s"] = 0.20
    result, truth = run_episode(
        curved_scenario(300),
        load_vehicle("configs/vehicle.yaml"),
        300,
        duration_s=0.5,
        export_prefix=tmp_path / "latency",
        sensor_config=sensors,
    )
    acquisition = __import__("pandas").read_csv(tmp_path / "latency.acquisition.csv")
    delivered = __import__("pandas").read_csv(tmp_path / "latency.observations.csv")
    gnss_acq = acquisition[acquisition["channel"] == "gnss"]
    initial = gnss_acq.iloc[0]
    assert initial["measurement_time_s"] == 0.0
    assert initial["arrival_time_s"] == 0.2
    assert result.steps == 10
    assert result.simulation_duration_s == 0.5
    assert truth.loc[truth["timestamp_s"] <= 0.2, "speed_m_s"].max() == 0.0
    assert truth.loc[truth["timestamp_s"] > 0.2, "speed_m_s"].max() > 0.0
    pending = delivered.loc[delivered["decision_time_s"] < 0.2]
    received = delivered.loc[delivered["decision_time_s"] >= 0.2].iloc[0]
    assert not pending["gnss_valid"].any()
    assert received["gnss_fresh"]
    assert received["gnss_arrival_time_s"] <= received["gnss_decision_time_s"]


def test_initial_sensor_acquisition_is_recorded_and_dropout_holds(tmp_path):
    sensors = load_yaml("configs/sensors.yaml")
    sensors["gnss"]["dropout_probability"] = 1.0
    result, _ = run_episode(
        curved_scenario(300),
        load_vehicle("configs/vehicle.yaml"),
        300,
        duration_s=1.5,
        export_prefix=tmp_path / "startup",
        sensor_config=sensors,
    )
    acquisition = __import__("pandas").read_csv(tmp_path / "startup.acquisition.csv")
    assert set(acquisition["channel"]) >= {"gnss", "imu", "odometry", "lidar", "steering_feedback"}
    assert acquisition["measurement_time_s"].min() == 0.0
    assert result.controlled_stop
    assert result.terminal_reason == "initialization_timeout"
    assert result.simulation_duration_s > 0.0


def test_episode_manifest_has_full_fingerprint_and_hashes(tmp_path):
    result, _ = run_episode(
        curved_scenario(300),
        load_vehicle("configs/vehicle.yaml"),
        300,
        duration_s=1.0,
        export_prefix=tmp_path / "episode",
        sensor_config=load_yaml("configs/sensors.yaml"),
        nominal_config=load_nominal_vehicle("configs/vehicle.yaml"),
    )
    manifest_path = tmp_path / "episode_manifest.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    assert manifest["episode_id"] == result.episode_id
    assert manifest["schema_version"] == "milestone-1d/v2"
    assert manifest["scenario_group"]
    assert manifest["config_fingerprint"]
    assert len(manifest["artifact_sha256"]) >= 8
