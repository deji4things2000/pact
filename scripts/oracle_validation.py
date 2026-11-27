import argparse
import csv
from pathlib import Path

from secure_robot_navigation.cli import load_nominal_vehicle, load_vehicle
from secure_robot_navigation.config import load_yaml
from secure_robot_navigation.simulation.runner import run_episode
from secure_robot_navigation.simulation.scenario import SCENARIO_FACTORIES


def run_suite(output_path: Path, start_seed: int) -> bool:
    physical = load_vehicle("configs/vehicle.yaml")
    nominal = load_nominal_vehicle("configs/nominal_vehicle.yaml")
    sensors = load_yaml("configs/sensors.yaml")
    output_path.parent.mkdir(parents=True, exist_ok=True)
    passed = True
    with output_path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.writer(handle)
        writer.writerow(
            [
                "family",
                "seed",
                "mode",
                "episode_id",
                "goal_reached",
                "collision",
                "timeout",
                "terminal_reason",
                "steps",
                "distance_traveled_m",
                "final_distance_m",
                "minimum_clearance_m",
            ]
        )
        for family, factory in SCENARIO_FACTORIES.items():
            for offset in range(10):
                seed = start_seed + offset
                result, _ = run_episode(
                    factory(seed),
                    physical,
                    seed,
                    duration_s=20.0,
                    goal_tolerance_m=0.20,
                    sensor_config=sensors,
                    nominal_config=nominal,
                    controller_mode="ideal-state-diagnostic",
                )
                passed = (
                    result.goal_reached
                    and not result.collision
                    and not result.timeout
                    and passed
                )
                writer.writerow(
                    [
                        family,
                        seed,
                        "ideal-state-diagnostic",
                        result.episode_id,
                        result.goal_reached,
                        result.collision,
                        result.timeout,
                        result.terminal_reason,
                        result.steps,
                        result.distance_traveled_m,
                        result.final_distance_m,
                        result.minimum_clearance_m,
                    ]
                )
    return passed


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--start-seed", type=int, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    raise SystemExit(0 if run_suite(args.output, args.start_seed) else 1)


if __name__ == "__main__":
    main()
