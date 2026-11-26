import argparse
import json
import math
import random
import sys
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt

from .config import load_yaml
from .simulation.ackermann import VehicleParams
from .simulation.runner import run_episode
from .simulation.scenario import straight_scenario


def load_vehicle(params_path: str | Path | None = None) -> VehicleParams:
    data = {}
    if params_path:
        data = load_yaml(params_path)
    return VehicleParams(
        wheelbase_m=float(data.get("wheelbase_m", 0.26)),
        dt_s=float(data.get("dt_s", 0.05)),
        max_steering_rad=float(data.get("max_steering_rad", math.radians(30))),
        max_steering_rate_rad_s=float(data.get("max_steering_rate_rad_s", 1.0)),
        max_speed_m_s=float(data.get("max_speed_m_s", 1.0)),
        max_accel_m_s2=float(data.get("max_accel_m_s2", 1.0)),
        max_braking_m_s2=float(data.get("max_braking_m_s2", 2.0)),
        length_m=float(data.get("length_m", 0.42)),
        width_m=float(data.get("width_m", 0.30)),
    )


def command_simulate(args: argparse.Namespace) -> int:
    config = load_yaml(args.config)
    vehicle_path = config.get("vehicle")
    params = load_vehicle(vehicle_path)
    result, _frame = run_episode(
        straight_scenario(args.seed),
        params,
        args.seed,
        duration_s=float(config.get("episode_duration_s", 20)),
        goal_tolerance_m=float(config.get("goal_tolerance_m", 0.20)),
        export_prefix=Path(config.get("output_dir", "results")) / f"nominal_seed_{args.seed}",
    )
    manifest = Path(config.get("output_dir", "results")) / f"nominal_seed_{args.seed}_manifest.json"
    manifest.parent.mkdir(parents=True, exist_ok=True)
    manifest.write_text(json.dumps(result.__dict__, indent=2), encoding="utf-8")
    print(json.dumps(result.__dict__, indent=2))
    return 0


def command_generate(args: argparse.Namespace) -> int:
    config = load_yaml(args.config)
    params = load_vehicle(config.get("vehicle"))
    output = Path(config.get("output_dir", "results"))
    output.mkdir(parents=True, exist_ok=True)
    summaries = []
    for i in range(args.episodes):
        seed = int(config.get("seed", 42)) + i
        result, _ = run_episode(
            straight_scenario(seed),
            params,
            seed,
            duration_s=float(config.get("episode_duration_s", 20)),
            goal_tolerance_m=float(config.get("goal_tolerance_m", 0.20)),
        )
        summaries.append(result.__dict__)
    (output / "generation_manifest.json").write_text(
        json.dumps(summaries, indent=2), encoding="utf-8"
    )
    print(
        json.dumps(
            {"episodes": len(summaries), "output": str(output / "generation_manifest.json")},
            indent=2,
        )
    )
    return 0


def command_split(args: argparse.Namespace) -> int:
    config = load_yaml(args.config)
    seed = int(config.get("seed", 42))
    episode_count = int(config.get("episodes", 20))
    rng = random.Random(seed)
    ids = [f"{seed + i:08d}" for i in range(episode_count)]
    rng.shuffle(ids)
    train = ids[: int(0.7 * episode_count)]
    val = ids[int(0.7 * episode_count) : int(0.85 * episode_count)]
    test = ids[int(0.85 * episode_count) :]
    manifest = {
        "seed": seed,
        "train": train,
        "val": val,
        "test": test,
        "episode_disjoint": len(set(train) & set(val) & set(test)) == 0,
    }
    path = Path("data/splits/split_manifest.json")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    print(json.dumps(manifest, indent=2))
    return 0


def command_unimplemented(args: argparse.Namespace) -> int:
    print(f"{args.command} is scaffolded and not a completed experimental result.")
    return 0


def command_plot(args: argparse.Namespace) -> int:
    config = load_yaml(args.config)
    output = Path(config.get("output_dir", "results"))
    frame = None
    csv_files = sorted(output.glob("nominal_seed_*.csv"))
    if csv_files:
        import pandas as pd

        frame = pd.read_csv(csv_files[0])
    if frame is None or frame.empty:
        print("No nominal trajectory CSV found; run simulate first.", file=sys.stderr)
        return 2
    fig, ax = plt.subplots(figsize=(8, 6))
    ax.plot(frame["x_m"], frame["y_m"], label="nominal trajectory")
    ax.scatter([frame["x_m"].iloc[0]], [frame["y_m"].iloc[0]], marker="o", label="start")
    ax.scatter([frame["x_m"].iloc[-1]], [frame["y_m"].iloc[-1]], marker="x", label="end")
    ax.set_aspect("equal")
    ax.set_xlabel("x (m)")
    ax.set_ylabel("y (m)")
    ax.grid(True)
    ax.legend()
    path = output / "nominal_trajectory.png"
    fig.tight_layout()
    fig.savefig(path, dpi=150)
    plt.close(fig)
    print(str(path))
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="python -m secure_robot_navigation.cli")
    sub = parser.add_subparsers(dest="command", required=True)
    common = sub.add_parser("simulate")
    common.add_argument("--config", required=True)
    common.add_argument("--seed", type=int, default=42)
    common.set_defaults(handler=command_simulate)
    common = sub.add_parser("generate")
    common.add_argument("--config", required=True)
    common.add_argument("--episodes", type=int, default=20)
    common.set_defaults(handler=command_generate)
    common = sub.add_parser("split")
    common.add_argument("--config", required=True)
    common.set_defaults(handler=command_split)
    for name in ("train", "evaluate", "benchmark"):
        common = sub.add_parser(name)
        common.add_argument("--config", required=True)
        common.add_argument("--model", choices=["A", "B"], default="A")
        common.set_defaults(handler=command_unimplemented)
    common = sub.add_parser("plot")
    common.add_argument("--config", required=True)
    common.set_defaults(handler=command_plot)
    return parser


def main() -> None:
    parser = build_parser()
    args = parser.parse_args()
    try:
        raise SystemExit(args.handler(args))
    except (FileNotFoundError, ValueError, TypeError, KeyError) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main()
