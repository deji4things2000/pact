import argparse
import csv
import math
from pathlib import Path

from secure_robot_navigation.cli import load_nominal_vehicle, load_vehicle
from secure_robot_navigation.config import load_yaml
from secure_robot_navigation.simulation.ackermann import PhysicalVehicleConfig
from secure_robot_navigation.simulation.runner import run_episode
from secure_robot_navigation.simulation.scenario import curved_scenario


def run_stress(output_path: Path) -> bool:
    physical = load_vehicle("configs/vehicle.yaml")
    nominal = load_nominal_vehicle("configs/nominal_vehicle.yaml")
    sensors = load_yaml("configs/sensors.yaml")
    results = []

    mismatch = PhysicalVehicleConfig(
        **{
            **physical.__dict__,
            "wheelbase_m": 0.286,
            "length_m": 0.446,
            "front_overhang_m": 0.08,
            "actuator_tau_s": 0.25,
            "max_accel_m_s2": 0.1,
            "max_braking_m_s2": 0.15,
        }
    )
    mismatch_result, _ = run_episode(
        curved_scenario(777),
        mismatch,
        777,
        duration_s=1.0,
        nominal_config=nominal,
        sensor_config=sensors,
    )
    results.append(
        (
            "physical_mismatch_and_bounds",
            mismatch_result.max_acceleration_m_s2 <= mismatch.max_accel_m_s2 + 1e-12
            and mismatch_result.max_braking_m_s2 <= mismatch.max_braking_m_s2 + 1e-12
            and mismatch_result.max_steering_rate_rad_s
            <= mismatch.max_steering_rate_rad_s + 1e-12,
            mismatch_result.terminal_reason,
            mismatch_result.max_acceleration_m_s2,
            mismatch_result.max_braking_m_s2,
        )
    )

    latency_sensors = {key: dict(value) for key, value in sensors.items()}
    latency_sensors["gnss"]["latency_s"] = 0.2
    latency_result, latency_truth = run_episode(
        curved_scenario(778),
        physical,
        778,
        duration_s=0.5,
        nominal_config=nominal,
        sensor_config=latency_sensors,
    )
    stationary_until_arrival = (
        latency_truth.loc[latency_truth["timestamp_s"] <= 0.2, "speed_m_s"].max() == 0.0
    )
    moving_after_arrival = (
        latency_truth.loc[latency_truth["timestamp_s"] > 0.2, "speed_m_s"].max() > 0.0
    )
    results.append(
        (
            "gnss_latency_startup_recovery",
            stationary_until_arrival and moving_after_arrival,
            latency_result.terminal_reason,
            latency_result.simulation_duration_s,
            latency_result.distance_traveled_m,
        )
    )

    dropout_sensors = {key: dict(value) for key, value in sensors.items()}
    dropout_sensors["gnss"]["dropout_probability"] = 1.0
    dropout_sensors["initialization_timeout_s"] = 0.5
    dropout_result, dropout_truth = run_episode(
        curved_scenario(779),
        physical,
        779,
        duration_s=1.0,
        nominal_config=nominal,
        sensor_config=dropout_sensors,
    )
    results.append(
        (
            "permanent_initial_gnss_dropout",
            dropout_result.terminal_reason == "initialization_timeout"
            and dropout_result.controlled_stop
            and dropout_truth["speed_m_s"].max() == 0.0,
            dropout_result.terminal_reason,
            dropout_result.simulation_duration_s,
            dropout_result.distance_traveled_m,
        )
    )

    invalid_horizon_rejected = False
    try:
        run_episode(
            curved_scenario(780),
            physical,
            780,
            duration_s=0.075,
            nominal_config=nominal,
            sensor_config=sensors,
        )
    except ValueError as exc:
        invalid_horizon_rejected = "integral multiple" in str(exc)
    results.append(
        ("nonintegral_horizon_rejected", invalid_horizon_rejected, "expected ValueError", 0.075, math.nan)
    )

    output_path.parent.mkdir(parents=True, exist_ok=True)
    with output_path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.writer(handle)
        writer.writerow(["case", "passed", "terminal_reason", "metric_a", "metric_b"])
        writer.writerows(results)
    return all(row[1] for row in results)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    raise SystemExit(0 if run_stress(args.output) else 1)


if __name__ == "__main__":
    main()
