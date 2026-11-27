import argparse
import csv
from pathlib import Path

from secure_robot_navigation.cli import load_nominal_vehicle, load_vehicle
from secure_robot_navigation.config import load_yaml
from secure_robot_navigation.simulation.runner import run_episode
from secure_robot_navigation.simulation.scenario import SCENARIO_FACTORIES


def run_suite(output_path: Path, start_seed: int, mode: str = "operational") -> bool:
    output_path.parent.mkdir(parents=True, exist_ok=True)
    physical = load_vehicle("configs/vehicle.yaml")
    nominal = load_nominal_vehicle("configs/nominal_vehicle.yaml")
    sensors = load_yaml("configs/sensors.yaml")
    rows_by_family = {family: [] for family in SCENARIO_FACTORIES}
    with output_path.open("w", newline="", encoding="utf-8") as handle:
        columns = (
            "family",
            "seed",
            "mode",
            "episode_id",
            "scenario_group",
            "config_fingerprint",
            "goal_reached",
            "collision",
            "timeout",
            "controlled_stop",
            "terminal_reason",
            "steps",
            "simulation_duration_s",
            "distance_traveled_m",
            "final_distance_m",
            "tracking_rmse_m",
            "minimum_clearance_m",
            "max_velocity_m_s",
            "max_steering_rad",
            "max_steering_rate_rad_s",
            "max_acceleration_m_s2",
            "max_braking_m_s2",
        )
        writer = csv.DictWriter(handle, fieldnames=columns)
        writer.writeheader()
        for family, factory in SCENARIO_FACTORIES.items():
            for offset in range(10):
                seed = start_seed + offset
                result, frame = run_episode(
                    factory(seed),
                    physical,
                    seed,
                    duration_s=20.0,
                    goal_tolerance_m=0.20,
                    sensor_config=sensors,
                    nominal_config=nominal,
                    controller_mode=mode,
                )
                row = {
                    "family": family,
                    "seed": seed,
                    "mode": mode,
                    "scenario_group": str(frame["scenario_group"].iloc[0]),
                    "config_fingerprint": str(frame["config_fingerprint"].iloc[0]),
                    **result.__dict__,
                }
                rows_by_family[family].append(row)
                writer.writerow({column: row.get(column) for column in columns})
    return all(
        sum(bool(row["goal_reached"]) for row in rows) >= 9
        and not any(bool(row["collision"]) for row in rows)
        and not any(bool(row["timeout"]) for row in rows)
        for rows in rows_by_family.values()
    )


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--start-seed", type=int, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument(
        "--mode",
        choices=("operational", "ideal-state-diagnostic"),
        default="operational",
    )
    args = parser.parse_args()
    raise SystemExit(0 if run_suite(args.output, args.start_seed, args.mode) else 1)


if __name__ == "__main__":
    main()
