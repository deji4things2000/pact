from __future__ import annotations

import argparse
import csv
import json
import subprocess
import sys
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from secure_robot_navigation.cli import (
    _validate_split_manifest,
    load_nominal_vehicle,
    load_vehicle,
)
from secure_robot_navigation.config import load_yaml
from secure_robot_navigation.simulation.ackermann import PhysicalVehicleConfig
from secure_robot_navigation.simulation.runner import run_episode
from secure_robot_navigation.simulation.scenario import SCENARIO_FACTORIES, curved_scenario


def _write_rows(path: Path, rows: list[dict[str, object]]) -> None:
    if not rows:
        raise ValueError(f"cannot write empty evidence table: {path}")
    with path.open("w", newline="", encoding="utf-8") as file:
        writer = csv.DictWriter(file, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def _plot_config(output_dir: Path, path: Path) -> None:
    config = load_yaml("configs/experiment.yaml")
    config["output_dir"] = str(output_dir.resolve())
    config["vehicle"] = str((ROOT / "configs/vehicle.yaml").resolve())
    config["nominal_vehicle"] = str((ROOT / "configs/nominal_vehicle.yaml").resolve())
    config["sensors"] = str((ROOT / "configs/sensors.yaml").resolve())
    path.write_text(yaml.safe_dump(config, sort_keys=False), encoding="utf-8")


def _plot_episode(config_path: Path, episode_id: str) -> None:
    subprocess.run(
        [
            sys.executable,
            "-m",
            "secure_robot_navigation.cli",
            "plot",
            "--config",
            str(config_path),
            "--episode-id",
            episode_id,
        ],
        cwd=ROOT,
        check=True,
        capture_output=True,
        text=True,
    )


def _write_group_split(episodes: list[dict[str, str]], path: Path) -> None:
    groups = sorted({item["scenario_group"] for item in episodes})
    if len(groups) < 3:
        raise ValueError("representative episode set needs three scenario groups to split")
    group_partitions = {
        "train": groups[:-2],
        "val": [groups[-2]],
        "test": [groups[-1]],
    }
    group_to_partition = {
        group: partition
        for partition, partition_groups in group_partitions.items()
        for group in partition_groups
    }
    scenario_groups = {
        item["episode_id"]: item["scenario_group"] for item in episodes
    }
    episode_partitions = {
        partition: [
            episode_id
            for episode_id, group in scenario_groups.items()
            if group_to_partition[group] == partition
        ]
        for partition in group_partitions
    }
    manifest = {
        **episode_partitions,
        "scenario_groups": scenario_groups,
        "expected_episodes": len(episodes),
        "partitioned_episodes": len(scenario_groups),
        "all_expected_partitioned": True,
        "pairwise_disjoint": True,
        "group_policy": "scenario_group; geometry-matched variants stay together",
        "group_partitions": group_partitions,
        "group_disjoint": True,
    }
    _validate_split_manifest(manifest)
    path.write_text(json.dumps(manifest, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def _episode_row(result, frame, suite: str, seed: int, family: str) -> dict[str, object]:
    return {
        "suite": suite,
        "family": family,
        "seed": seed,
        "episode_id": result.episode_id,
        "scenario_group": str(frame["scenario_group"].iloc[0]),
        "config_fingerprint": str(frame["config_fingerprint"].iloc[0]),
        "goal_reached": result.goal_reached,
        "collision": result.collision,
        "timeout": result.timeout,
        "controlled_stop": result.controlled_stop,
        "terminal_reason": result.terminal_reason,
        "steps": result.steps,
        "simulation_duration_s": result.simulation_duration_s,
        "distance_traveled_m": result.distance_traveled_m,
        "final_distance_m": result.final_distance_m,
        "minimum_clearance_m": result.minimum_clearance_m,
        "max_velocity_m_s": result.max_velocity_m_s,
        "max_steering_rad": result.max_steering_rad,
        "max_steering_rate_rad_s": result.max_steering_rate_rad_s,
        "max_acceleration_m_s2": result.max_acceleration_m_s2,
        "max_braking_m_s2": result.max_braking_m_s2,
    }


def generate(output_dir: Path) -> Path:
    if output_dir.exists():
        raise FileExistsError(f"refusing to overwrite evidence directory: {output_dir}")
    output_dir.mkdir(parents=True)
    representative_dir = output_dir / "representative"
    robustness_dir = output_dir / "robustness"
    representative_dir.mkdir()
    robustness_dir.mkdir()
    physical = load_vehicle(str(ROOT / "configs/vehicle.yaml"))
    nominal = load_nominal_vehicle(str(ROOT / "configs/nominal_vehicle.yaml"))
    sensors = load_yaml(ROOT / "configs/sensors.yaml")
    representative_rows = []
    representative_episodes = []
    plot_config = representative_dir / "plot_experiment.yaml"
    _plot_config(representative_dir, plot_config)

    for offset, (family, factory) in enumerate(SCENARIO_FACTORIES.items()):
        seed = 970 + offset
        result, frame = run_episode(
            factory(seed),
            physical,
            seed,
            duration_s=20.0,
            sensor_config=sensors,
            nominal_config=nominal,
            export_prefix=representative_dir / f"{family}_{seed}",
        )
        representative_rows.append(
            _episode_row(result, frame, "representative", seed, family)
        )
        representative_episodes.append(
            {
                "episode_id": result.episode_id,
                "scenario_group": str(frame["scenario_group"].iloc[0]),
            }
        )
        _plot_episode(plot_config, result.episode_id)

    _write_rows(representative_dir / "episode_results.csv", representative_rows)
    _write_group_split(
        representative_episodes, representative_dir / "split_manifest.json"
    )

    robustness_cases = []
    gnss_latency = {key: dict(value) for key, value in sensors.items()}
    gnss_latency["gnss"]["latency_s"] = 0.2
    robustness_cases.append(
        ("startup_gnss_200ms_latency", 960, curved_scenario, gnss_latency, physical, 20.0)
    )
    lidar_dropout = {key: dict(value) for key, value in sensors.items()}
    lidar_dropout["lidar"]["dropout_probability"] = 1.0
    robustness_cases.append(
        ("benign_lidar_dropout", 961, curved_scenario, lidar_dropout, physical, 20.0)
    )
    odometry_loss = {key: dict(value) for key, value in sensors.items()}
    odometry_loss["odometry"]["dropout_probability"] = 1.0
    robustness_cases.append(
        ("essential_odometry_loss", 962, curved_scenario, odometry_loss, physical, 2.0)
    )
    mismatch_wheelbase = physical.wheelbase_m * 1.04
    mismatched_physical = PhysicalVehicleConfig(
        **{
            **physical.__dict__,
            "wheelbase_m": mismatch_wheelbase,
            "length_m": (
                physical.rear_overhang_m
                + mismatch_wheelbase
                + physical.front_overhang_m
            ),
            "actuator_tau_s": physical.actuator_tau_s * 1.25,
            "max_accel_m_s2": physical.max_accel_m_s2 * 0.75,
            "max_braking_m_s2": physical.max_braking_m_s2 * 0.75,
        }
    )
    robustness_cases.append(
        ("physical_nominal_mismatch", 963, curved_scenario, sensors, mismatched_physical, 20.0)
    )
    initialization_timeout = {key: dict(value) for key, value in sensors.items()}
    initialization_timeout["gnss"]["dropout_probability"] = 1.0
    initialization_timeout["initialization_timeout_s"] = 0.5
    robustness_cases.append(
        (
            "initialization_timeout",
            964,
            curved_scenario,
            initialization_timeout,
            physical,
            1.0,
        )
    )

    robustness_rows = []
    for case, seed, factory, sensor_settings, plant, duration in robustness_cases:
        result, frame = run_episode(
            factory(seed),
            plant,
            seed,
            duration_s=duration,
            sensor_config=sensor_settings,
            nominal_config=nominal,
            export_prefix=robustness_dir / f"{case}_{seed}",
        )
        robustness_rows.append(
            _episode_row(result, frame, case, seed, "curved")
        )
    _write_rows(robustness_dir / "episode_results.csv", robustness_rows)

    (output_dir / "config_snapshot.yaml").write_text(
        yaml.safe_dump(
            {
                "vehicle": yaml.safe_load(
                    (ROOT / "configs/vehicle.yaml").read_text(encoding="utf-8")
                ),
                "nominal_vehicle": yaml.safe_load(
                    (ROOT / "configs/nominal_vehicle.yaml").read_text(encoding="utf-8")
                ),
                "sensors": sensors,
                "scenario_families": list(SCENARIO_FACTORIES),
                "representative_seeds": list(range(970, 975)),
                "robustness_seeds": list(range(960, 965)),
            },
            sort_keys=False,
        ),
        encoding="utf-8",
    )
    return output_dir


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Generate representative and robustness Milestone 1E datasets."
    )
    parser.add_argument("--output-dir", type=Path, required=True)
    args = parser.parse_args()
    result = generate(args.output_dir.resolve())
    print(f"Generated representative and robustness evidence under {result}")


if __name__ == "__main__":
    main()
