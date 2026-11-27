import hashlib
import json
from argparse import Namespace
from pathlib import Path
from types import SimpleNamespace

import pandas as pd
import pytest

from secure_robot_navigation.cli import load_vehicle
from secure_robot_navigation.config import load_yaml
from secure_robot_navigation.simulation.ackermann import VehicleParams
from secure_robot_navigation.simulation.environment import Map2D
from secure_robot_navigation.simulation.runner import run_episode
from secure_robot_navigation.simulation.scenario import Scenario, curved_scenario
from secure_robot_navigation.simulation.sensor_messages import (
    SensorAcquisitionMessage,
    SensorDeliveryQueue,
)
from secure_robot_navigation.simulation.vehicle_config import NominalVehicleConfig


def _sensors():
    return load_yaml("configs/sensors.yaml")


def test_runner_default_nominal_configuration_is_independent_of_physical_plant(monkeypatch):
    import secure_robot_navigation.simulation.runner as runner_module

    calls = []
    original = runner_module.pure_pursuit_control_result

    def spy(state, waypoints, wheelbase_m, *args, **kwargs):
        calls.append((wheelbase_m, kwargs))
        return original(state, waypoints, wheelbase_m, *args, **kwargs)

    monkeypatch.setattr(runner_module, "pure_pursuit_control_result", spy)
    nominal = NominalVehicleConfig()
    base = load_vehicle("configs/vehicle.yaml")
    mismatch = VehicleParams(
        **{
            **base.__dict__,
            "wheelbase_m": 0.286,
            "length_m": 0.446,
            "front_overhang_m": 0.08,
            "actuator_tau_s": 0.2,
        }
    )
    run_episode(curved_scenario(300), mismatch, 300, duration_s=0.1, nominal_config=nominal)

    assert calls
    assert all(call[0] == nominal.wheelbase_m for call in calls)
    assert calls[0][1].get("lookahead_m") == nominal.lookahead_m
    assert calls[0][1].get("speed_gain") == nominal.speed_gain


def test_cli_nominal_config_is_separate_and_passes_configured_controller_gains(
    tmp_path, monkeypatch
):
    import secure_robot_navigation.cli as cli_module

    config_path = tmp_path / "vehicle.yaml"
    config_path.write_text(
        "wheelbase_m: 0.286\n"
        "dt_s: 0.05\n"
        "length_m: 0.446\n"
        "rear_overhang_m: 0.08\n"
        "front_overhang_m: 0.08\n"
        "nominal:\n"
        "  wheelbase_m: 0.26\n"
        "  lookahead_m: 1.1\n"
        "  speed_gain: 2.2\n",
        encoding="utf-8",
    )
    nominal = cli_module.load_nominal_vehicle(config_path)
    assert nominal.wheelbase_m == 0.26
    assert nominal.lookahead_m == 1.1
    assert nominal.speed_gain == 2.2


def test_physical_acceleration_and_braking_limits_are_enforced_by_plant():
    nominal = NominalVehicleConfig(max_accel_m_s2=1.0, max_braking_m_s2=2.0)
    physical = VehicleParams(max_accel_m_s2=0.1, max_braking_m_s2=0.15)
    result, _ = run_episode(
        curved_scenario(300),
        physical,
        300,
        duration_s=2.0,
        nominal_config=nominal,
        sensor_config=_sensors(),
    )
    assert result.max_acceleration_m_s2 <= physical.max_accel_m_s2 + 1e-12
    assert result.max_braking_m_s2 <= physical.max_braking_m_s2 + 1e-12


def test_physical_braking_limit_is_enforced_during_an_actual_stop():
    physical = VehicleParams(max_accel_m_s2=0.1, max_braking_m_s2=0.15)
    scenario = Scenario(
        "physical-braking",
        Map2D(),
        (0.0, 0.0, 0.0, 0.5),
        (0.03, 0.0),
        ((0.0, 0.0), (0.015, 0.0), (0.03, 0.0)),
    )
    sensors = _sensors()
    sensors["gnss"]["noise_std_m"] = 0.0
    sensors["odometry"]["speed_noise_std_m_s"] = 0.0
    result, _ = run_episode(
        scenario,
        physical,
        99,
        duration_s=0.2,
        goal_tolerance_m=0.001,
        nominal_config=NominalVehicleConfig(max_braking_m_s2=2.0),
        sensor_config=sensors,
    )
    assert 0 < result.max_braking_m_s2 <= physical.max_braking_m_s2 + 1e-12


@pytest.mark.parametrize("physical_braking", [0.15, 0.60])
def test_hidden_physical_braking_does_not_change_nominal_stop_command(
    physical_braking, tmp_path, monkeypatch
):
    import secure_robot_navigation.simulation.runner as runner_module

    sensors = _sensors()
    sensors["essential_sensor_max_age_s"] = 0.04
    original = runner_module.acquire_sensor_batch

    def drop_after_initial(*args, **kwargs):
        config = args[9]
        if args[2] > 0.0:
            config["gnss"]["dropout_probability"] = 1.0
            config["odometry"]["dropout_probability"] = 1.0
        return original(*args, **kwargs)

    monkeypatch.setattr(runner_module, "acquire_sensor_batch", drop_after_initial)
    physical = VehicleParams(max_braking_m_s2=physical_braking)
    run_episode(
        curved_scenario(300),
        physical,
        300,
        duration_s=0.3,
        export_prefix=tmp_path / f"stop-{physical_braking}",
        nominal_config=NominalVehicleConfig(max_braking_m_s2=2.0),
        sensor_config=sensors,
    )
    operational = pd.read_csv(tmp_path / f"stop-{physical_braking}.operational.csv")
    stop_commands = operational.loc[operational["intended_accel_m_s2"] < 0]
    assert not stop_commands.empty
    assert (stop_commands["intended_accel_m_s2"] == -2.0).all()


def test_initialization_timeout_equal_to_episode_horizon_is_terminal():
    sensors = _sensors()
    sensors["gnss"]["dropout_probability"] = 1.0
    sensors["initialization_timeout_s"] = 1.0
    result, truth = run_episode(
        curved_scenario(300),
        load_vehicle("configs/vehicle.yaml"),
        300,
        duration_s=1.0,
        nominal_config=NominalVehicleConfig(),
        sensor_config=sensors,
    )
    assert result.terminal_reason == "initialization_timeout"
    assert result.steps == 20
    assert result.distance_traveled_m == pytest.approx(0.0)
    assert truth["timestamp_s"].iloc[-1] == pytest.approx(1.0)
    assert len(truth) == 21
    assert truth["timestamp_s"].is_unique


@pytest.mark.parametrize(
    ("latency_s", "expected_reason", "expected_movement"),
    [
        (0.95, "timeout", True),
        (1.0, "timeout", False),
        (1.05, "initialization_timeout", False),
    ],
)
def test_initialization_arrival_before_at_or_after_deadline(
    latency_s, expected_reason, expected_movement
):
    sensors = _sensors()
    sensors["gnss"]["latency_s"] = latency_s
    sensors["gnss"]["stale_limit_s"] = 2.0
    sensors["essential_sensor_max_age_s"] = 2.0
    sensors["initialization_timeout_s"] = 1.0
    result, truth = run_episode(
        curved_scenario(300),
        load_vehicle("configs/vehicle.yaml"),
        300,
        duration_s=1.0,
        nominal_config=NominalVehicleConfig(),
        sensor_config=sensors,
    )
    assert result.terminal_reason == expected_reason
    moved = truth["speed_m_s"].max() > 0.0
    assert moved is expected_movement
    if not expected_movement:
        assert result.distance_traveled_m == pytest.approx(0.0)
    assert result.steps == 20
    assert truth["timestamp_s"].iloc[-1] == pytest.approx(1.0)
    assert len(truth) == result.steps + 1


def test_initialization_timeout_after_horizon_is_general_timeout():
    sensors = _sensors()
    sensors["gnss"]["dropout_probability"] = 1.0
    sensors["initialization_timeout_s"] = 1.5
    result, truth = run_episode(
        curved_scenario(300),
        load_vehicle("configs/vehicle.yaml"),
        300,
        duration_s=1.0,
        nominal_config=NominalVehicleConfig(),
        sensor_config=sensors,
    )
    assert result.terminal_reason == "timeout"
    assert result.timeout
    assert result.steps == 20
    assert result.distance_traveled_m == pytest.approx(0.0)
    assert truth["timestamp_s"].iloc[-1] == pytest.approx(1.0)


def test_expired_gnss_blocks_controller_before_next_scheduled_sample(tmp_path):
    sensors = _sensors()
    sensors["gnss"]["stale_limit_s"] = 0.01
    sensors["essential_sensor_max_age_s"] = 0.5
    run_episode(
        curved_scenario(300),
        load_vehicle("configs/vehicle.yaml"),
        300,
        duration_s=0.1,
        export_prefix=tmp_path / "short-gnss-freshness",
        nominal_config=NominalVehicleConfig(),
        sensor_config=sensors,
    )
    observations = pd.read_csv(tmp_path / "short-gnss-freshness.observations.csv")
    operational = pd.read_csv(tmp_path / "short-gnss-freshness.operational.csv")
    assert observations.iloc[1]["gnss_status"] == "stale"
    assert operational.iloc[1]["intended_accel_m_s2"] <= 0.0


def test_global_freshness_limit_is_stricter_than_channel_limit(tmp_path):
    sensors = _sensors()
    sensors["essential_sensor_max_age_s"] = 0.01
    sensors["gnss"]["stale_limit_s"] = 0.5
    run_episode(
        curved_scenario(300),
        load_vehicle("configs/vehicle.yaml"),
        300,
        duration_s=0.1,
        export_prefix=tmp_path / "global-freshness",
        nominal_config=NominalVehicleConfig(),
        sensor_config=sensors,
    )
    observations = pd.read_csv(tmp_path / "global-freshness.observations.csv")
    operational = pd.read_csv(tmp_path / "global-freshness.operational.csv")
    assert observations.iloc[1]["gnss_status"] == "stale"
    assert operational.iloc[1]["intended_accel_m_s2"] <= 0.0


def test_freshness_expiry_boundary_is_inclusive_for_held_measurements(tmp_path):
    sensors = _sensors()
    sensors["essential_sensor_max_age_s"] = 0.5
    sensors["gnss"]["stale_limit_s"] = 0.05
    run_episode(
        curved_scenario(300),
        load_vehicle("configs/vehicle.yaml"),
        300,
        duration_s=0.1,
        export_prefix=tmp_path / "freshness-boundary",
        nominal_config=NominalVehicleConfig(),
        sensor_config=sensors,
    )
    observations = pd.read_csv(tmp_path / "freshness-boundary.observations.csv")
    assert observations.iloc[1]["gnss_age_s"] == pytest.approx(0.05)
    assert observations.iloc[1]["gnss_status"] == "held"
    assert observations.iloc[1]["gnss_valid"]


def test_delayed_sensor_is_rejected_if_expired_before_arrival(tmp_path):
    sensors = _sensors()
    sensors["essential_sensor_max_age_s"] = 0.5
    sensors["initialization_timeout_s"] = 0.2
    sensors["gnss"]["latency_s"] = 0.2
    sensors["gnss"]["stale_limit_s"] = 0.05
    result, _ = run_episode(
        curved_scenario(300),
        load_vehicle("configs/vehicle.yaml"),
        300,
        duration_s=0.3,
        export_prefix=tmp_path / "expired-late",
        nominal_config=NominalVehicleConfig(),
        sensor_config=sensors,
    )
    observations = pd.read_csv(tmp_path / "expired-late.observations.csv")
    at_arrival = observations.loc[observations["decision_time_s"] == 0.2].iloc[0]
    assert at_arrival["gnss_status"] == "stale"
    assert not at_arrival["gnss_valid"]
    assert result.terminal_reason == "initialization_timeout"


def test_estimator_recovers_when_fresh_initialization_measurement_arrives(tmp_path, monkeypatch):
    import secure_robot_navigation.simulation.runner as runner_module

    sensors = _sensors()
    original = runner_module.acquire_sensor_batch

    def drop_only_initial_gnss(*args, **kwargs):
        config = args[9]
        measurement_time = args[2]
        if measurement_time == 0.0:
            config["gnss"]["dropout_probability"] = 1.0
        else:
            config["gnss"]["dropout_probability"] = 0.0
        return original(*args, **kwargs)

    monkeypatch.setattr(runner_module, "acquire_sensor_batch", drop_only_initial_gnss)
    result, truth = run_episode(
        curved_scenario(300),
        load_vehicle("configs/vehicle.yaml"),
        300,
        duration_s=0.5,
        export_prefix=tmp_path / "recovery",
        nominal_config=NominalVehicleConfig(),
        sensor_config=sensors,
    )
    observations = pd.read_csv(tmp_path / "recovery.observations.csv")
    assert observations.loc[observations["decision_time_s"] < 0.1, "gnss_valid"].eq(False).all()
    assert observations.loc[observations["decision_time_s"] == 0.1, "gnss_fresh"].iloc[0]
    assert truth.loc[truth["timestamp_s"] > 0.1, "speed_m_s"].max() > 0.0
    assert result.terminal_reason == "timeout"


def test_delayed_initial_gnss_recovers_after_arrival_without_early_motion():
    import secure_robot_navigation.simulation.runner as runner_module

    sensors = _sensors()
    sensors["gnss"]["latency_s"] = 0.2
    observed_commands = []
    original = runner_module.pure_pursuit_control_result

    def spy(state, *args, **kwargs):
        observed_commands.append((state.x, state.y, state.v))
        return original(state, *args, **kwargs)

    runner_module.pure_pursuit_control_result = spy
    try:
        result, truth = run_episode(
            curved_scenario(300),
            load_vehicle("configs/vehicle.yaml"),
            300,
            duration_s=0.5,
            nominal_config=NominalVehicleConfig(),
            sensor_config=sensors,
        )
    finally:
        runner_module.pure_pursuit_control_result = original

    assert result.steps == 10
    assert result.simulation_duration_s == pytest.approx(0.5)
    assert observed_commands
    assert truth.loc[truth["timestamp_s"] <= 0.2, "speed_m_s"].max() == 0.0
    assert truth.loc[truth["timestamp_s"] > 0.2, "speed_m_s"].max() > 0.0


@pytest.mark.parametrize(
    "channel", ["gnss", "odometry", "imu", "lidar", "steering_feedback"]
)
def test_t0_dropout_is_applied_to_every_sensor(channel, monkeypatch):
    import secure_robot_navigation.simulation.runner as runner_module

    sensors = _sensors()
    sensors[channel]["dropout_probability"] = 1.0
    messages = []
    original = runner_module.acquire_sensor_batch

    def spy(*args, **kwargs):
        batch = original(*args, **kwargs)
        messages.extend(message for message in batch if message.measurement_time_s == 0.0)
        return batch

    monkeypatch.setattr(runner_module, "acquire_sensor_batch", spy)
    run_episode(
        curved_scenario(300),
        load_vehicle("configs/vehicle.yaml"),
        300,
        duration_s=0.1,
        nominal_config=NominalVehicleConfig(),
        sensor_config=sensors,
    )
    channel_name = "steering_feedback" if channel == "steering_feedback" else channel
    sample = next(message for message in messages if message.channel == channel_name)
    assert sample.valid is False
    assert sample.values and all(value is None for value in sample.values.values())


def test_initial_lidar_sample_contains_a_real_scan():
    import secure_robot_navigation.simulation.runner as runner_module

    messages = []
    original = runner_module.acquire_sensor_batch

    def spy(*args, **kwargs):
        batch = original(*args, **kwargs)
        messages.extend(message for message in batch if message.measurement_time_s == 0)
        return batch

    runner_module.acquire_sensor_batch = spy
    try:
        run_episode(
            curved_scenario(300),
            load_vehicle("configs/vehicle.yaml"),
            300,
            duration_s=0.1,
            nominal_config=NominalVehicleConfig(),
            sensor_config=_sensors(),
        )
    finally:
        runner_module.acquire_sensor_batch = original
    lidar = next(message for message in messages if message.channel == "lidar")
    assert lidar.valid
    assert len(lidar.values["lidar_ranges"]) == _sensors()["lidar"]["rays"]
    assert any(value > 0 for value in lidar.values["lidar_ranges"])


def test_sensor_queue_rejects_late_obsolete_and_duplicate_sequences():
    queue = SensorDeliveryQueue("gnss")
    queue.enqueue(SensorAcquisitionMessage("gnss", 2, 0.0, 0.1, True, {"x": 2}, {}, True, False))
    queue.enqueue(SensorAcquisitionMessage("gnss", 1, 0.0, 0.2, True, {"x": 1}, {}, True, False))
    queue.enqueue(SensorAcquisitionMessage("gnss", 2, 0.0, 0.3, True, {"x": 2}, {}, True, False))

    delivered = [queue.deliver(t) for t in (0.1, 0.2, 0.3)]
    assert [message.sequence if message else None for message in delivered] == [2, None, None]


def test_sensor_messages_are_deeply_immutable_and_timestamps_are_validated():
    source_values = {"scan": [1.0, 2.0]}
    message = SensorAcquisitionMessage(
        "lidar", 1, 0.0, 0.0, True, source_values, {"scan": "m"}, True, False
    )
    source_values["scan"][0] = 9.0
    assert message.values["scan"] == (1.0, 2.0)
    with pytest.raises(TypeError):
        message.values["new"] = 1.0
    with pytest.raises(ValueError):
        SensorAcquisitionMessage("gnss", 1, 0.2, 0.1, True, {}, {}, True, False)


def test_operational_observations_record_channel_specific_causal_timestamps(tmp_path):
    sensors = _sensors()
    sensors["gnss"]["latency_s"] = 0.2
    run_episode(
        curved_scenario(300),
        load_vehicle("configs/vehicle.yaml"),
        300,
        duration_s=0.5,
        export_prefix=tmp_path / "timing",
        nominal_config=NominalVehicleConfig(),
        sensor_config=sensors,
    )
    observations = pd.read_csv(tmp_path / "timing.observations.csv")
    expected = {
        "gnss_measurement_time_s",
        "gnss_arrival_time_s",
        "gnss_decision_time_s",
        "gnss_sequence",
        "gnss_age_s",
    }
    assert expected <= set(observations.columns)
    received = observations[observations["gnss_valid"]]
    assert not received.empty
    assert (
        received["gnss_arrival_time_s"]
        >= received["gnss_measurement_time_s"] + 0.2 - 1e-12
    ).all()
    assert (received["gnss_arrival_time_s"] <= received["gnss_decision_time_s"]).all()


def test_receiver_distinguishes_pending_dropped_not_due_and_held_samples(tmp_path):
    sensors = _sensors()
    sensors["gnss"]["latency_s"] = 0.2
    sensors["imu"]["dropout_probability"] = 1.0
    run_episode(
        curved_scenario(300),
        load_vehicle("configs/vehicle.yaml"),
        300,
        duration_s=0.1,
        export_prefix=tmp_path / "statuses",
        nominal_config=NominalVehicleConfig(),
        sensor_config=sensors,
    )
    observations = pd.read_csv(tmp_path / "statuses.observations.csv")
    t0 = observations.iloc[0]
    later = observations.iloc[1]
    assert t0["gnss_status"] == "pending"
    assert t0["imu_status"] == "dropped"
    assert later["gnss_status"] == "pending"
    assert later["lidar_status"] == "held"
    assert later["gnss_fresh"] == 0
    acquisition = pd.read_csv(tmp_path / "statuses.acquisition.csv")
    lidar_not_due = acquisition.query("channel == 'lidar' and tick == 1").iloc[0]
    assert lidar_not_due["status"] == "not_due"


def test_delivered_sample_is_held_without_repeated_fresh_correction(tmp_path):
    run_episode(
        curved_scenario(300),
        load_vehicle("configs/vehicle.yaml"),
        300,
        duration_s=0.1,
        export_prefix=tmp_path / "held",
        nominal_config=NominalVehicleConfig(),
        sensor_config=_sensors(),
    )
    observations = pd.read_csv(tmp_path / "held.observations.csv")
    t0, later = observations.iloc[0], observations.iloc[1]
    assert t0["gnss_fresh"] == 1
    assert later["gnss_fresh"] == 0
    assert later["gnss_status"] == "held"
    assert later["gnss_sequence"] == t0["gnss_sequence"]


def test_expired_sample_is_reported_stale_not_not_due_or_held(tmp_path):
    sensors = _sensors()
    sensors["gnss"]["stale_limit_s"] = 0.01
    sensors["essential_sensor_max_age_s"] = 1.0
    run_episode(
        curved_scenario(300),
        load_vehicle("configs/vehicle.yaml"),
        300,
        duration_s=0.1,
        export_prefix=tmp_path / "stale",
        nominal_config=NominalVehicleConfig(),
        sensor_config=sensors,
    )
    observations = pd.read_csv(tmp_path / "stale.observations.csv")
    assert observations.iloc[1]["gnss_status"] == "stale"
    assert observations.iloc[1]["gnss_valid"] == 0
    assert observations.iloc[1]["gnss_fresh"] == 0


def test_nondefault_odometry_rate_reports_sample_interval_wheel_displacement(monkeypatch):
    import secure_robot_navigation.simulation.runner as runner_module

    sensors = _sensors()
    sensors["odometry"]["rate_hz"] = 10.0
    sensors["odometry"]["speed_noise_std_m_s"] = 0.0
    sensors["gnss"]["noise_std_m"] = 0.0
    messages = []
    original = runner_module.acquire_sensor_batch

    def spy(*args, **kwargs):
        batch = original(*args, **kwargs)
        messages.extend(
            message
            for message in batch
            if message.channel == "odometry" and message.measurement_time_s == 0.1
        )
        return batch

    monkeypatch.setattr(runner_module, "acquire_sensor_batch", spy)
    _result, truth = run_episode(
        curved_scenario(300),
        load_vehicle("configs/vehicle.yaml"),
        300,
        duration_s=0.1,
        nominal_config=NominalVehicleConfig(),
        sensor_config=sensors,
    )
    assert messages and messages[0].valid
    expected_distance = sum(
        ((row.x_m - previous.x_m) ** 2 + (row.y_m - previous.y_m) ** 2) ** 0.5
        for previous, row in zip(truth.iloc[:-1].itertuples(), truth.iloc[1:].itertuples())
    )
    assert messages[0].values["wheel_distance_m"] == pytest.approx(expected_distance)


def test_command_records_cannot_use_delayed_sensor_messages_early(tmp_path):
    sensors = _sensors()
    sensors["gnss"]["latency_s"] = 0.2
    run_episode(
        curved_scenario(300),
        load_vehicle("configs/vehicle.yaml"),
        300,
        duration_s=0.3,
        export_prefix=tmp_path / "causal",
        nominal_config=NominalVehicleConfig(),
        sensor_config=sensors,
    )
    operational = pd.read_csv(tmp_path / "causal.operational.csv")
    prior = operational[operational["command_issue_time_s"] < 0.2]
    assert all(
        json.loads(value)["gnss"] is None
        for value in prior["message_ids_used"]
    )
    at_arrival = operational.loc[operational["command_issue_time_s"] == 0.2].iloc[0]
    assert json.loads(at_arrival["message_ids_used"])["gnss"] == 1


def test_delayed_odometry_does_not_influence_pre_arrival_commands(tmp_path):
    sensors = _sensors()
    sensors["odometry"]["latency_s"] = 0.2
    result, truth = run_episode(
        curved_scenario(300),
        load_vehicle("configs/vehicle.yaml"),
        300,
        duration_s=0.3,
        export_prefix=tmp_path / "delayed-odom",
        nominal_config=NominalVehicleConfig(),
        sensor_config=sensors,
    )
    operational = pd.read_csv(tmp_path / "delayed-odom.operational.csv")
    prior = operational[operational["command_issue_time_s"] < 0.2]
    assert all(json.loads(value)["odometry"] is None for value in prior["message_ids_used"])
    assert (prior["command_estimate_v_m_s"] == 0.0).all()
    before_arrival = truth.loc[(truth["timestamp_s"] - 0.15).abs() < 1e-12, "speed_m_s"]
    assert not before_arrival.empty
    assert before_arrival.iloc[0] == 0.0
    after_arrival = truth.loc[truth["timestamp_s"] > 0.2, "speed_m_s"]
    assert after_arrival.max() > 0.0
    at_arrival = operational.loc[operational["command_issue_time_s"] == 0.2].iloc[0]
    assert json.loads(at_arrival["message_ids_used"])["odometry"] == 1
    assert result.steps == 6


def test_nonzero_heading_uses_configured_prior_not_hidden_scenario_heading(monkeypatch):
    import secure_robot_navigation.simulation.runner as runner_module

    base = curved_scenario(300)
    scenario = Scenario(
        base.map_id,
        base.map_data,
        (base.start[0], base.start[1], 0.2, base.start[3]),
        base.goal,
        base.waypoints,
    )
    sensors = _sensors()
    sensors["initial_pose"] = {
        "heading_prior_rad": 0.4,
        "heading_prior_source": "configured_external_prior",
        "heading_prior_std_rad": 0.1,
    }
    seen = []
    original = runner_module.pure_pursuit_control_result

    def spy(state, *args, **kwargs):
        seen.append(state.psi)
        return original(state, *args, **kwargs)

    monkeypatch.setattr(runner_module, "pure_pursuit_control_result", spy)
    run_episode(
        scenario,
        load_vehicle("configs/vehicle.yaml"),
        300,
        duration_s=0.1,
        nominal_config=NominalVehicleConfig(),
        sensor_config=sensors,
    )
    assert seen
    assert seen[0] == pytest.approx(0.4)


def test_initial_intended_control_is_unchanged_by_hidden_physical_parameters(tmp_path):
    scenario = curved_scenario(300)
    sensors = _sensors()
    nominal = NominalVehicleConfig()
    physical = load_vehicle("configs/vehicle.yaml")
    mismatch = VehicleParams(
        **{
            **physical.__dict__,
            "wheelbase_m": 0.286,
            "length_m": 0.446,
            "front_overhang_m": 0.08,
            "actuator_tau_s": 0.25,
        }
    )
    base, _ = run_episode(
        scenario,
        physical,
        300,
        duration_s=0.1,
        export_prefix=tmp_path / "base",
        nominal_config=nominal,
        sensor_config=sensors,
    )
    changed, _ = run_episode(
        scenario,
        mismatch,
        300,
        duration_s=0.1,
        export_prefix=tmp_path / "mismatch",
        nominal_config=nominal,
        sensor_config=sensors,
    )
    assert base.episode_id != changed.episode_id
    base_command = pd.read_csv(tmp_path / "base.operational.csv").iloc[0]
    changed_command = pd.read_csv(tmp_path / "mismatch.operational.csv").iloc[0]
    assert base_command["intended_accel_m_s2"] == changed_command["intended_accel_m_s2"]
    assert base_command["intended_steering_rad"] == changed_command["intended_steering_rad"]


def test_permanent_initial_dropout_terminates_stationary_with_a_reason():
    sensors = _sensors()
    sensors["gnss"]["dropout_probability"] = 1.0
    sensors["initialization_timeout_s"] = 0.5
    result, truth = run_episode(
        curved_scenario(300),
        load_vehicle("configs/vehicle.yaml"),
        300,
        duration_s=2.0,
        nominal_config=NominalVehicleConfig(),
        sensor_config=sensors,
    )
    assert result.terminal_reason == "initialization_timeout"
    assert result.controlled_stop
    assert result.simulation_duration_s <= 0.55
    assert truth["speed_m_s"].max() == 0.0


def test_expired_essential_sensors_cause_bounded_stop_and_terminal_reason(monkeypatch):
    import secure_robot_navigation.simulation.runner as runner_module

    sensors = _sensors()
    sensors["essential_sensor_max_age_s"] = 0.1
    sensors["initialization_timeout_s"] = 0.2
    original = runner_module.acquire_sensor_batch

    def dropout_after_start(*args, **kwargs):
        sensor_config = args[9]
        measurement_time_s = args[2]
        if measurement_time_s > 0:
            sensor_config["gnss"]["dropout_probability"] = 1.0
            sensor_config["odometry"]["dropout_probability"] = 1.0
        return original(*args, **kwargs)

    monkeypatch.setattr(runner_module, "acquire_sensor_batch", dropout_after_start)
    result, truth = run_episode(
        curved_scenario(300),
        load_vehicle("configs/vehicle.yaml"),
        300,
        duration_s=2.0,
        nominal_config=NominalVehicleConfig(),
        sensor_config=sensors,
    )
    assert result.controlled_stop
    assert result.terminal_reason.startswith("essential_sensor_expired:")
    assert truth["speed_m_s"].iloc[-1] == pytest.approx(0.0)
    assert truth["speed_m_s"].max() <= 0.5


def test_real_cli_loader_passes_independent_nominal_settings_to_runner(
    tmp_path, monkeypatch
):
    import secure_robot_navigation.cli as cli_module

    vehicle = tmp_path / "vehicle.yaml"
    vehicle.write_text(
        "wheelbase_m: 0.286\n"
        "dt_s: 0.05\n"
        "length_m: 0.446\n"
        "rear_overhang_m: 0.08\n"
        "front_overhang_m: 0.08\n"
        "nominal:\n"
        "  wheelbase_m: 0.26\n"
        "  lookahead_m: 1.1\n"
        "  speed_gain: 2.2\n",
        encoding="utf-8",
    )
    sensor_file = tmp_path / "sensors.yaml"
    sensor_file.write_text("gnss: {rate_hz: 10}\n", encoding="utf-8")
    nominal_file = tmp_path / "nominal.yaml"
    nominal_file.write_text(
        "wheelbase_m: 0.26\nlookahead_m: 1.1\nspeed_gain: 2.2\n",
        encoding="utf-8",
    )
    experiment = tmp_path / "experiment.yaml"
    experiment.write_text(
        f"vehicle: {vehicle}\nnominal_vehicle: {nominal_file}\n"
        f"sensors: {sensor_file}\nscenario_family: curved\n",
        encoding="utf-8",
    )
    received = {}
    def fake_run_episode(*args, **kwargs):
        received.update(kwargs)
        return SimpleNamespace(episode_id="cli-test"), None

    monkeypatch.setattr(cli_module, "run_episode", fake_run_episode)
    args = Namespace(config=str(experiment), seed=300)
    cli_module.command_simulate(args)
    assert received["nominal_config"].wheelbase_m == 0.26
    assert received["nominal_config"].lookahead_m == 1.1
    assert received["nominal_config"].speed_gain == 2.2


def test_plot_rejects_unmatched_requested_episode(tmp_path, monkeypatch):
    import secure_robot_navigation.cli as cli_module

    output = tmp_path / "results"
    output.mkdir()
    config = tmp_path / "experiment.yaml"
    config.write_text(f"output_dir: {output}\n", encoding="utf-8")
    monkeypatch.chdir(tmp_path)
    with pytest.raises(ValueError, match="No episode manifest"):
        cli_module.command_plot(
            Namespace(config=str(config), episode_id="missing-episode")
        )


def test_group_split_validates_real_artifacts_and_keeps_groups_together(
    tmp_path, monkeypatch
):
    import secure_robot_navigation.cli as cli_module

    monkeypatch.chdir(tmp_path)
    output = tmp_path / "results"
    config = tmp_path / "experiment.yaml"
    config.write_text(
        f"seed: 42\n"
        f"episode_duration_s: 0.1\n"
        f"output_dir: {output}\n"
        f"vehicle: {Path(__file__).parents[2] / 'configs/vehicle.yaml'}\n"
        f"sensors: {Path(__file__).parents[2] / 'configs/sensors.yaml'}\n"
        "scenario_family: straight\n",
        encoding="utf-8",
    )
    split_path = tmp_path / "splits.json"
    from secure_robot_navigation.cli import command_generate, command_split

    command_generate(Namespace(config=str(config), episodes=3))
    from secure_robot_navigation.simulation.scenario import straight_scenario

    config_values = load_yaml(config)
    variant, _ = run_episode(
        straight_scenario(42),
        load_vehicle(config_values["vehicle"]),
        99,
        duration_s=0.1,
        export_prefix=output / "matched-variant",
        sensor_config=load_yaml(config_values["sensors"]),
        nominal_config=cli_module.load_nominal_vehicle(),
    )
    variant_manifest_path = output / "matched-variant_manifest.json"
    variant_manifest = json.loads(variant_manifest_path.read_text(encoding="utf-8"))
    generated_path = output / "generation_manifest.json"
    generated = json.loads(generated_path.read_text(encoding="utf-8"))
    generated.append(
        {
            "episode_id": variant.episode_id,
            "seed": variant.seed,
            "scenario_group": variant_manifest["scenario_group"],
            "manifest_path": str(variant_manifest_path.resolve()),
        }
    )
    generated_path.write_text(json.dumps(generated), encoding="utf-8")
    split_config = load_yaml(config)
    split_config["split_manifest"] = str(split_path)
    original = cli_module.load_yaml
    cli_module.load_yaml = lambda _path: split_config
    try:
        command_split(Namespace(config=str(config)))
    finally:
        cli_module.load_yaml = original
    split = json.loads(split_path.read_text(encoding="utf-8"))
    assert split["all_expected_partitioned"]
    assert split["pairwise_disjoint"]
    assert split["group_disjoint"]
    assert split["train"] and split["val"] and split["test"]
    partition_by_episode = {
        episode_id: partition
        for partition, episode_ids in (
            ("train", split["train"]),
            ("val", split["val"]),
            ("test", split["test"]),
        )
        for episode_id in episode_ids
    }
    groups = {}
    for episode in generated:
        groups.setdefault(episode["scenario_group"], []).append(episode["episode_id"])
    matched_group = next(members for members in groups.values() if len(members) > 1)
    assert len({partition_by_episode[episode_id] for episode_id in matched_group}) == 1
    assert (
        cli_module.command_plot(
            Namespace(config=str(config), episode_id=generated[0]["episode_id"])
        )
        == 0
    )
    assert (output / f"trajectory_{generated[0]['episode_id']}.png").is_file()


def test_valid_hashes_do_not_make_invalid_dataset_manifest_splittable(tmp_path, monkeypatch):
    import secure_robot_navigation.cli as cli_module

    monkeypatch.chdir(tmp_path)
    output = tmp_path / "results"
    output.mkdir()
    roles = {
        "truth_csv": ".csv",
        "truth_parquet": ".parquet",
        "observations_csv": ".observations.csv",
        "observations_parquet": ".observations.parquet",
        "acquisition_csv": ".acquisition.csv",
        "acquisition_parquet": ".acquisition.parquet",
        "operational_csv": ".operational.csv",
        "operational_parquet": ".operational.parquet",
    }
    artifact_roles = {}
    hashes = {}
    for role, suffix in roles.items():
        artifact = output / f"fake{suffix}"
        artifact.write_text("not a dataset", encoding="utf-8")
        artifact_roles[role] = str(artifact)
        hashes[str(artifact)] = hashlib.sha256(artifact.read_bytes()).hexdigest()
    manifest = {
        "episode_id": "fake",
        "scenario_group": "group-fake",
        "schema_version": "milestone-1d/v2",
        "controller_mode": "operational",
        "artifact_paths": list(artifact_roles.values()),
        "artifact_roles": artifact_roles,
        "artifact_sha256": hashes,
    }
    (output / "fake_42_manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
    (output / "generation_manifest.json").write_text(
        json.dumps([{"episode_id": "fake", "seed": 42}]),
        encoding="utf-8",
    )
    original = cli_module.load_yaml
    cli_module.load_yaml = lambda _path: {"seed": 42, "output_dir": "results"}
    try:
        with pytest.raises((ValueError, FileNotFoundError)):
            cli_module.command_split(Namespace(config="unused.yaml"))
    finally:
        cli_module.load_yaml = original


@pytest.mark.parametrize("defect", ["missing_artifact", "modified_artifact"])
def test_split_rejects_missing_or_hash_mismatched_artifact(tmp_path, monkeypatch, defect):
    import secure_robot_navigation.cli as cli_module

    output = tmp_path / "verified-results"
    output.mkdir()
    result, _ = run_episode(
        curved_scenario(300),
        load_vehicle("configs/vehicle.yaml"),
        300,
        duration_s=0.1,
        export_prefix=output / "episode",
        nominal_config=NominalVehicleConfig(),
        sensor_config=_sensors(),
    )
    manifest_path = output / "episode_manifest.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    generation = [
        {
            "episode_id": result.episode_id,
            "seed": result.seed,
            "scenario_group": manifest["scenario_group"],
            "manifest_path": str(manifest_path.resolve()),
        }
    ]
    (output / "generation_manifest.json").write_text(
        json.dumps(generation), encoding="utf-8"
    )
    artifact = Path(manifest["artifact_roles"]["truth_csv"])
    if defect == "missing_artifact":
        artifact.unlink()
    else:
        artifact.write_text(artifact.read_text(encoding="utf-8") + "\ncorruption", encoding="utf-8")
    config = {
        "seed": 42,
        "output_dir": str(output),
        "split_manifest": str(tmp_path / "split.json"),
    }
    original = cli_module.load_yaml
    cli_module.load_yaml = lambda _path: config
    try:
        expected = FileNotFoundError if defect == "missing_artifact" else ValueError
        with pytest.raises(expected):
            cli_module.command_split(Namespace(config="unused.yaml"))
    finally:
        cli_module.load_yaml = original
