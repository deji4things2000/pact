import argparse
import hashlib
import json
import math
import random
import sys
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt

from .config import load_yaml
from .data_schema import (
    FLOAT_TOLERANCE_ABS,
    FLOAT_TOLERANCE_REL,
    TABLE_FIELDS,
    arrow_schema,
    validate_arrow_schema,
    validate_schema_manifest,
)
from .semantic_validation import validate_episode_semantics
from .simulation.ackermann import PhysicalVehicleConfig
from .simulation.runner import run_episode
from .simulation.scenario import SCENARIO_FACTORIES


def json_safe(value):
    if isinstance(value, dict):
        return {key: json_safe(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [json_safe(item) for item in value]
    if isinstance(value, float) and not math.isfinite(value):
        return None
    return value


from .simulation.vehicle_config import NominalVehicleConfig


def load_vehicle(params_path: str | Path | None = None) -> PhysicalVehicleConfig:
    data = {}
    if params_path:
        data = load_yaml(params_path)
    return PhysicalVehicleConfig(
        wheelbase_m=float(data.get("wheelbase_m", 0.26)),
        dt_s=float(data.get("dt_s", 0.05)),
        max_steering_rad=float(data.get("max_steering_rad", math.radians(30))),
        max_steering_rate_rad_s=float(data.get("max_steering_rate_rad_s", 1.0)),
        max_speed_m_s=float(data.get("max_speed_m_s", 1.0)),
        max_accel_m_s2=float(data.get("max_accel_m_s2", 1.0)),
        max_braking_m_s2=float(data.get("max_braking_m_s2", 2.0)),
        length_m=float(data.get("length_m", 0.42)),
        width_m=float(data.get("width_m", 0.30)),
        rear_overhang_m=float(data.get("rear_overhang_m", 0.08)),
        front_overhang_m=float(data.get("front_overhang_m", 0.08)),
        actuator_tau_s=float(data.get("actuator_tau_s", 0.0)),
    )


def load_nominal_vehicle(params_path: str | Path | None = None) -> NominalVehicleConfig:
    data = {}
    if params_path:
        data = load_yaml(params_path)
    if "nominal" in data:
        nominal = data["nominal"]
    elif set(data) & {
        "dt_s",
        "max_steering_rate_rad_s",
        "length_m",
        "width_m",
        "rear_overhang_m",
        "front_overhang_m",
        "actuator_tau_s",
    }:
        nominal = {}
    else:
        nominal = data
    unsupported = set(nominal) - {
        "wheelbase_m",
        "max_steering_rad",
        "max_speed_m_s",
        "max_accel_m_s2",
        "max_braking_m_s2",
        "lookahead_m",
        "speed_gain",
    }
    if unsupported:
        raise ValueError(f"unsupported nominal vehicle settings: {sorted(unsupported)}")
    return NominalVehicleConfig(
        wheelbase_m=float(nominal.get("wheelbase_m", 0.26)),
        max_steering_rad=float(nominal.get("max_steering_rad", math.radians(30))),
        max_speed_m_s=float(nominal.get("max_speed_m_s", 1.0)),
        max_accel_m_s2=float(nominal.get("max_accel_m_s2", 1.0)),
        max_braking_m_s2=float(nominal.get("max_braking_m_s2", 2.0)),
        lookahead_m=float(nominal.get("lookahead_m", 0.8)),
        speed_gain=float(nominal.get("speed_gain", 1.5)),
    )


def command_simulate(args: argparse.Namespace) -> int:
    config = load_yaml(args.config)
    family = str(config.get("scenario_family", "straight"))
    if family not in SCENARIO_FACTORIES:
        raise ValueError(f"unknown scenario_family: {family}")
    scenario = SCENARIO_FACTORIES[family](args.seed)
    vehicle_path = config.get("vehicle")
    params = load_vehicle(vehicle_path)
    nominal = load_nominal_vehicle(config.get("nominal_vehicle"))
    sensors = load_yaml(config["sensors"]) if "sensors" in config else {}
    result, _frame = run_episode(
        scenario,
        params,
        args.seed,
        duration_s=float(config.get("episode_duration_s", 20)),
        goal_tolerance_m=float(config.get("goal_tolerance_m", 0.20)),
        export_prefix=Path(config.get("output_dir", "results")) / f"nominal_seed_{args.seed}",
        sensor_config=sensors,
        nominal_config=nominal,
    )
    print(json.dumps(json_safe(result.__dict__), indent=2, allow_nan=False))
    return 0


def command_generate(args: argparse.Namespace) -> int:
    if args.episodes <= 0:
        raise ValueError("episodes must be a positive integer")
    config = load_yaml(args.config)
    params = load_vehicle(config.get("vehicle"))
    nominal = load_nominal_vehicle(config.get("nominal_vehicle"))
    sensors = load_yaml(config["sensors"]) if "sensors" in config else {}
    family = str(config.get("scenario_family", "straight"))
    if family not in SCENARIO_FACTORIES:
        raise ValueError(f"unknown scenario_family: {family}")
    factory = SCENARIO_FACTORIES[family]
    output = Path(config.get("output_dir", "results"))
    output.mkdir(parents=True, exist_ok=True)
    summaries = []
    for i in range(args.episodes):
        seed = int(config.get("seed", 42)) + i
        result, _ = run_episode(
            factory(seed),
            params,
            seed,
            duration_s=float(config.get("episode_duration_s", 20)),
            goal_tolerance_m=float(config.get("goal_tolerance_m", 0.20)),
            export_prefix=output / f"episode_{family}_{seed}",
            sensor_config=sensors,
            nominal_config=nominal,
        )
        episode_manifest_path = output / f"episode_{family}_{seed}_manifest.json"
        episode_manifest = json.loads(episode_manifest_path.read_text(encoding="utf-8"))
        summaries.append(
            {
                **result.__dict__,
                "manifest_path": str(episode_manifest_path.resolve()),
                "scenario_group": episode_manifest["scenario_group"],
            }
        )
    (output / "generation_manifest.json").write_text(
        json.dumps(
            [
                {
                    key: None if isinstance(value, float) and not math.isfinite(value) else value
                    for key, value in summary.items()
                }
                for summary in summaries
            ],
            indent=2,
            allow_nan=False,
        ),
        encoding="utf-8",
    )
    print(
        json.dumps(
            {"episodes": len(summaries), "output": str(output / "generation_manifest.json")},
            indent=2,
        )
    )
    return 0


_ARTIFACT_ROLE_SUFFIXES = {
    "truth_csv": ".csv",
    "truth_parquet": ".parquet",
    "observations_csv": ".observations.csv",
    "observations_parquet": ".observations.parquet",
    "acquisition_csv": ".acquisition.csv",
    "acquisition_parquet": ".acquisition.parquet",
    "operational_csv": ".operational.csv",
    "operational_parquet": ".operational.parquet",
}

def _csv_cell(value: str, data_type):
    import pyarrow as pa

    if value == "":
        return None
    if pa.types.is_string(data_type):
        return value
    if pa.types.is_boolean(data_type):
        if value not in {"True", "False"}:
            raise ValueError(f"CSV boolean has invalid value {value!r}")
        return value == "True"
    if pa.types.is_integer(data_type):
        try:
            return int(value)
        except ValueError as exc:
            raise ValueError(f"CSV integer has invalid value {value!r}") from exc
    if pa.types.is_floating(data_type):
        try:
            result = float(value)
        except ValueError as exc:
            raise ValueError(f"CSV float has invalid value {value!r}") from exc
        if not math.isfinite(result):
            raise ValueError("CSV NaN/Infinity values are prohibited; use an empty cell")
        return result
    if pa.types.is_struct(data_type) or pa.types.is_list(data_type):
        try:
            result = json.loads(value)
        except json.JSONDecodeError as exc:
            raise ValueError("CSV nested value must be canonical JSON") from exc
        if pa.types.is_struct(data_type) and not isinstance(result, dict):
            raise ValueError("CSV struct value must decode to an object")
        if pa.types.is_struct(data_type) and not set(result).issubset(data_type.names):
            raise ValueError("CSV struct contains fields outside the authoritative schema")
        if pa.types.is_list(data_type) and not isinstance(result, list):
            raise ValueError("CSV list value must decode to an array")
        return result
    raise ValueError(f"Unsupported authoritative Arrow type: {data_type}")


def _values_equal(expected, actual) -> bool:
    if expected is None or actual is None:
        return expected is None and actual is None
    if isinstance(expected, bool) or isinstance(actual, bool):
        return type(expected) is bool and type(actual) is bool and expected == actual
    if isinstance(expected, (int, float)) and isinstance(actual, (int, float)):
        if not math.isfinite(float(expected)) or not math.isfinite(float(actual)):
            return False
        return math.isclose(
            float(expected),
            float(actual),
            rel_tol=FLOAT_TOLERANCE_REL,
            abs_tol=FLOAT_TOLERANCE_ABS,
        )
    if isinstance(expected, dict) and isinstance(actual, dict):
        return all(
            _values_equal(expected.get(key), actual.get(key))
            for key in expected.keys() | actual.keys()
        )
    if isinstance(expected, list) and isinstance(actual, list):
        return len(expected) == len(actual) and all(
            _values_equal(left, right) for left, right in zip(expected, actual, strict=True)
        )
    return type(expected) is type(actual) and expected == actual


def _validate_csv_parquet_equivalence(table: str, csv_path: Path, arrow_table) -> None:
    import pandas as pd

    csv_frame = pd.read_csv(csv_path, dtype=str, keep_default_na=False)
    if list(csv_frame.columns) != list(TABLE_FIELDS[table]):
        raise ValueError(f"{table} CSV header differs from authoritative column order")
    parquet_rows = arrow_table.to_pylist()
    if len(csv_frame) != len(parquet_rows):
        raise ValueError(f"{table} CSV/Parquet row counts differ")
    schema = arrow_schema(table)
    for row_index, csv_row in enumerate(csv_frame.itertuples(index=False, name=None)):
        for column_index, field in enumerate(schema):
            try:
                csv_value = _csv_cell(csv_row[column_index], field.type)
            except ValueError as exc:
                raise ValueError(
                    f"{table} CSV row {row_index}, column {field.name}: {exc}"
                ) from exc
            parquet_value = parquet_rows[row_index][field.name]
            if not _values_equal(csv_value, parquet_value):
                raise ValueError(
                    f"{table} CSV/Parquet semantic mismatch at row {row_index}, "
                    f"column {field.name}"
                )


def _validate_episode_artifacts(manifest: dict) -> None:
    import pandas as pd
    import pyarrow.parquet as pq

    if not isinstance(manifest, dict) or manifest.get("schema_version") != "milestone-1d/v2":
        raise ValueError("Invalid episode manifest schema version")
    if manifest.get("controller_mode") != "operational":
        raise ValueError("Only operational episodes can be partitioned")
    roles = manifest.get("artifact_roles")
    if not isinstance(roles, dict) or set(roles) != set(_ARTIFACT_ROLE_SUFFIXES):
        raise ValueError("Episode manifest must define all eight exact artifact roles")
    paths = list(roles.values())
    if len(paths) != len(set(paths)) or len(manifest.get("artifact_paths", [])) != len(paths):
        raise ValueError("Episode artifact paths must be unique")
    if set(paths) != set(manifest.get("artifact_paths", [])):
        raise ValueError("Artifact role paths do not exactly match artifact_paths")
    truth_path_text = roles["truth_csv"]
    if not truth_path_text.endswith(".csv"):
        raise ValueError("truth_csv artifact must have the exact .csv role suffix")
    prefix = truth_path_text[:-4]
    for role, suffix in _ARTIFACT_ROLE_SUFFIXES.items():
        if roles[role] != prefix + suffix:
            raise ValueError(f"Artifact role {role} has an unexpected path")
    hashes = manifest.get("artifact_sha256")
    if not isinstance(hashes, dict) or set(hashes) != set(paths):
        raise ValueError("Manifest must hash every exact artifact path and no others")
    for path, digest in hashes.items():
        if (
            not isinstance(digest, str)
            or len(digest) != 64
            or any(character not in "0123456789abcdef" for character in digest)
        ):
            raise ValueError(f"Missing or malformed SHA-256 for {path}")
        file_path = Path(path)
        if not file_path.is_file():
            raise FileNotFoundError(f"Missing episode artifact: {file_path}")
        actual = hashlib.sha256(file_path.read_bytes()).hexdigest()
        if actual != digest:
            raise ValueError(f"Artifact hash mismatch: {file_path}")

    table_frames = {}
    semantic_tables = {}
    table_schemas = manifest.get("table_schemas")
    if not isinstance(table_schemas, dict) or set(table_schemas) != set(TABLE_FIELDS):
        raise ValueError("Manifest must include typed schemas for all four tables")
    for table in ("truth", "observations", "acquisition", "operational"):
        csv_path = Path(roles[f"{table}_csv"])
        parquet_path = Path(roles[f"{table}_parquet"])
        csv_frame = pd.read_csv(csv_path)
        arrow_table = pq.read_table(parquet_path)
        validate_arrow_schema(table, arrow_table.schema)
        parquet_frame = arrow_table.to_pandas()
        semantic_tables[table] = arrow_table.to_pylist()
        expected = set(TABLE_FIELDS[table])
        schema = table_schemas[table]
        if not isinstance(schema, dict):
            raise TypeError(f"Malformed {table} table schema")
        validate_schema_manifest(table, schema)
        for path, frame in ((csv_path, csv_frame), (parquet_path, parquet_frame)):
            if set(frame.columns) != expected:
                raise ValueError(f"Invalid {table} schema in {path}")
            if list(frame.columns) != list(TABLE_FIELDS[table]):
                raise ValueError(f"{table} column order differs from authoritative schema")
            if len(frame) and not (frame["episode_id"].astype(str) == manifest["episode_id"]).all():
                raise ValueError(f"Episode ID mismatch in {path}")
        if len(csv_frame) != len(parquet_frame):
            raise ValueError(f"CSV/Parquet row count mismatch for {table}")
        _validate_csv_parquet_equivalence(table, csv_path, arrow_table)
        table_frames[table] = csv_frame

    truth = table_frames["truth"]
    if truth.empty or truth["tick"].duplicated().any():
        raise ValueError("Truth table must contain unique tick rows including initial state")
    if "scenario_group" not in manifest or not (
        truth["scenario_group"].astype(str) == str(manifest["scenario_group"])
    ).all():
        raise ValueError("Truth scenario group differs from episode manifest")
    truth = truth.sort_values("tick")
    if list(truth["tick"].astype(int)) != list(range(len(truth))):
        raise ValueError("Truth tick keys must be contiguous from zero")
    expected_times = truth["tick"].astype(float) * float(truth["dt_s"].iloc[0])
    if not (abs(truth["timestamp_s"].astype(float) - expected_times) <= 1e-10).all():
        raise ValueError("Truth timestamps do not align with physical ticks")
    if truth["timestamp_s"].duplicated().any() or not truth["timestamp_s"].is_monotonic_increasing:
        raise ValueError("Truth timestamps must be unique and monotonic")
    result = manifest.get("result")
    if not isinstance(result, dict) or len(truth) != int(result.get("steps", -1)) + 1:
        raise ValueError("Truth row count must equal completed steps plus the initial state")

    observations = table_frames["observations"]
    operational = table_frames["operational"]
    if observations["tick"].duplicated().any():
        raise ValueError("Observation decision ticks must be unique")
    for channel in ("gnss", "imu", "odometry", "lidar", "steering_feedback"):
        measurement = observations[f"{channel}_measurement_time_s"]
        arrival = observations[f"{channel}_arrival_time_s"]
        decision = observations[f"{channel}_decision_time_s"]
        valid_time = measurement.notna() | arrival.notna()
        if (measurement[valid_time] > arrival[valid_time] + 1e-12).any():
            raise ValueError(f"{channel} message arrives before its measurement")
        if (arrival[valid_time] > decision[valid_time] + 1e-12).any():
            raise ValueError(f"{channel} observation was delivered before arrival")
        if (decision.astype(float) - observations["decision_time_s"].astype(float)).abs().max() > 1e-12:
            raise ValueError(f"{channel} decision timestamps are misaligned")
        age = observations[f"{channel}_age_s"]
        if ((decision[age.notna()] - measurement[age.notna()] - age[age.notna()]).abs() > 1e-9).any():
            raise ValueError(f"{channel} observation age is inconsistent")
    acquisition = table_frames["acquisition"]
    if acquisition.duplicated(["channel", "sequence"]).any():
        raise ValueError("Acquisition channel/sequence keys must be unique")
    if not set(acquisition["channel"].dropna()).issubset(
        {"gnss", "imu", "odometry", "lidar", "steering_feedback"}
    ):
        raise ValueError("Unknown acquisition channel in artifact")
    valid_flags = acquisition["valid"].astype(bool)
    scheduled_flags = acquisition["scheduled"].astype(bool)
    dropped_flags = acquisition["dropped"].astype(bool)
    if (
        (valid_flags & dropped_flags)
        | (dropped_flags & ~scheduled_flags)
        | (valid_flags & ~scheduled_flags)
        | (scheduled_flags & ~valid_flags & ~dropped_flags)
    ).any():
        raise ValueError("Acquisition validity and dropout audit flags are inconsistent")
    for channel, group in acquisition.groupby("channel", sort=False):
        if not group["sequence"].is_monotonic_increasing:
            raise ValueError(f"{channel} acquisition sequences are not monotonic")
        sensor_settings = manifest.get("sensor_parameters", {}).get(channel, {})
        latency_s = float(sensor_settings.get("latency_s", 0.0))
        if (
            abs(
                group["arrival_time_s"].astype(float)
                - group["measurement_time_s"].astype(float)
                - latency_s
            )
            > 1e-10
        ).any():
            raise ValueError(f"{channel} acquisition latency does not match configured arrivals")
    if operational["tick"].duplicated().any():
        raise ValueError("Operational command ticks must be unique")
    expected_command_ticks = list(range(int(result.get("steps", -1))))
    if list(operational.sort_values("tick")["tick"].astype(int)) != expected_command_ticks:
        raise ValueError("Operational command rows must match completed physical intervals")
    for frame, time_column in (
        (observations, "decision_time_s"),
        (operational, "command_issue_time_s"),
    ):
        if frame[time_column].isna().any() or not frame[time_column].is_monotonic_increasing:
            raise ValueError(f"{time_column} must be present and monotonic")

    acquisition_keys = {
        (str(row.channel), int(row.sequence)): float(row.arrival_time_s)
        for row in acquisition.itertuples()
    }
    for row in operational.itertuples():
        if abs(row.estimator_decision_time_s - row.command_issue_time_s) > 1e-12:
            raise ValueError("Commands cannot use estimates from a different decision time")
        try:
            ids_used = json.loads(row.message_ids_used)
        except (TypeError, json.JSONDecodeError) as exc:
            raise ValueError("Operational message_ids_used is not valid JSON") from exc
        if set(ids_used) != {"gnss", "imu", "odometry", "lidar", "steering_feedback"}:
            raise ValueError("Operational message IDs must cover every sensor channel")
        for channel, sequence in ids_used.items():
            if sequence is None:
                continue
            key = (channel, int(sequence))
            if key not in acquisition_keys:
                raise ValueError("Operational command references an unknown sensor message")
            if acquisition_keys[key] > row.command_issue_time_s + 1e-12:
                raise ValueError("Operational command references a future sensor arrival")
    validate_episode_semantics(semantic_tables, manifest)


def command_split(args: argparse.Namespace) -> int:
    config = load_yaml(args.config)
    seed = int(config.get("seed", 42))
    generated_path = Path(config.get("output_dir", "results")) / "generation_manifest.json"
    if not generated_path.is_file():
        raise FileNotFoundError(
            f"Generated episode manifest not found: {generated_path}. Run generate first."
        )
    generated = json.loads(generated_path.read_text(encoding="utf-8"))
    if not isinstance(generated, list) or not generated:
        raise ValueError("Generation manifest must be a nonempty episode list")
    ids = [str(item["episode_id"]) for item in generated]
    if len(ids) != len(set(ids)):
        raise ValueError("Generated episode IDs contain duplicates")
    episode_count = len(ids)
    if episode_count == 0:
        raise ValueError("Generated episode manifest contains no episodes")
    output_dir = Path(config.get("output_dir", "results"))
    verified = []
    manifest_paths = set()
    for item in generated:
        if not isinstance(item, dict) or not item.get("manifest_path"):
            raise ValueError("Generation entry must contain the exact episode manifest_path")
        manifest_path = Path(item["manifest_path"])
        if not manifest_path.is_absolute():
            manifest_path = (output_dir / manifest_path).resolve()
        if not manifest_path.is_file():
            raise FileNotFoundError(f"Missing episode manifest: {manifest_path}")
        if str(manifest_path.resolve()) in manifest_paths:
            raise ValueError("Generation manifest contains duplicate episode manifest paths")
        manifest_paths.add(str(manifest_path.resolve()))
        episode_manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        if episode_manifest.get("episode_id") != item["episode_id"]:
            raise ValueError("Episode manifest ID does not match generation record")
        if int(episode_manifest.get("seed", -1)) != int(item.get("seed", -2)):
            raise ValueError("Episode manifest seed does not match generation record")
        if not episode_manifest.get("scenario_group") or not episode_manifest.get(
            "config_fingerprint"
        ):
            raise ValueError("Episode manifest is missing scenario/config identity")
        if episode_manifest.get("controller_mode") != "operational":
            raise ValueError("Oracle diagnostic episodes cannot enter operational splits")
        if item.get("scenario_group") != episode_manifest.get("scenario_group"):
            raise ValueError("Scenario group does not match exact episode manifest")
        _validate_episode_artifacts(episode_manifest)
        verified.append(
            {
                "episode_id": item["episode_id"],
                "scenario_group": episode_manifest["scenario_group"],
            }
        )

    group_ids = sorted({item["scenario_group"] for item in verified})
    if len(group_ids) < 3:
        raise ValueError("At least three distinct scenario groups are required for nonempty splits")
    rng = random.Random(seed)
    rng.shuffle(group_ids)
    train_group_count = max(1, int(0.70 * len(group_ids)))
    val_group_count = max(1, int(0.15 * len(group_ids)))
    if train_group_count + val_group_count >= len(group_ids):
        train_group_count = len(group_ids) - 2
        val_group_count = 1
    train_groups = set(group_ids[:train_group_count])
    val_groups = set(group_ids[train_group_count : train_group_count + val_group_count])
    test_groups = set(group_ids[train_group_count + val_group_count :])
    group_partition = {
        **{group: "train" for group in train_groups},
        **{group: "val" for group in val_groups},
        **{group: "test" for group in test_groups},
    }
    train = [item["episode_id"] for item in verified if group_partition[item["scenario_group"]] == "train"]
    val = [item["episode_id"] for item in verified if group_partition[item["scenario_group"]] == "val"]
    test = [item["episode_id"] for item in verified if group_partition[item["scenario_group"]] == "test"]
    train_set, val_set, test_set = set(train), set(val), set(test)
    pairwise_disjoint = (
        train_set.isdisjoint(val_set)
        and train_set.isdisjoint(test_set)
        and val_set.isdisjoint(test_set)
    )
    union = train_set | val_set | test_set
    manifest = {
        "seed": seed,
        "train": train,
        "val": val,
        "test": test,
        "scenario_groups": {
            item["episode_id"]: item["scenario_group"] for item in verified
        },
        "expected_episodes": len(ids),
        "partitioned_episodes": len(union),
        "all_expected_partitioned": union == set(ids),
        "pairwise_disjoint": pairwise_disjoint,
        "group_policy": "scenario_group; all geometry-matched variants stay together",
        "group_partitions": {
            "train": sorted(train_groups),
            "val": sorted(val_groups),
            "test": sorted(test_groups),
        },
        "group_disjoint": train_groups.isdisjoint(val_groups)
        and train_groups.isdisjoint(test_groups)
        and val_groups.isdisjoint(test_groups),
    }
    _validate_split_manifest(manifest)
    path = Path(config.get("split_manifest", "data/splits/split_manifest.json"))
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary_path = path.with_name(path.name + ".tmp")
    temporary_path.write_text(json.dumps(manifest, indent=2, allow_nan=False), encoding="utf-8")
    temporary_path.replace(path)
    print(json.dumps(manifest, indent=2, allow_nan=False))
    return 0


def _validate_split_manifest(manifest: dict) -> None:
    if not isinstance(manifest, dict):
        raise TypeError("Split manifest must be an object")
    partitions = ("train", "val", "test")
    scenario_groups = manifest.get("scenario_groups")
    group_partitions = manifest.get("group_partitions")
    if not isinstance(scenario_groups, dict) or not scenario_groups:
        raise ValueError("Split manifest must map every episode to its scenario group")
    if not isinstance(group_partitions, dict) or set(group_partitions) != set(partitions):
        raise ValueError("Split manifest must define all three scenario-group partitions")
    episode_sets = {}
    for partition in partitions:
        episode_ids = manifest.get(partition)
        if not isinstance(episode_ids, list) or not episode_ids:
            raise ValueError(f"{partition} partition must be a nonempty episode list")
        if len(episode_ids) != len(set(episode_ids)):
            raise ValueError(f"{partition} partition contains duplicate episode IDs")
        episode_sets[partition] = set(episode_ids)
    if any(
        not episode_sets[left].isdisjoint(episode_sets[right])
        for index, left in enumerate(partitions)
        for right in partitions[index + 1 :]
    ):
        raise ValueError("Episode partitions overlap")
    assigned_episodes = set().union(*episode_sets.values())
    if assigned_episodes != set(scenario_groups):
        raise ValueError("Split partitions do not cover the exact scenario-group episode map")
    group_sets = {
        partition: set(group_partitions[partition])
        for partition in partitions
    }
    if any(
        not group_sets[left].isdisjoint(group_sets[right])
        for index, left in enumerate(partitions)
        for right in partitions[index + 1 :]
    ):
        raise ValueError("Scenario group leakage across split partitions")
    if set().union(*group_sets.values()) != set(scenario_groups.values()):
        raise ValueError("Scenario group partitions do not cover the episode group map")
    for partition in partitions:
        expected = {
            episode_id
            for episode_id, group in scenario_groups.items()
            if group in group_sets[partition]
        }
        if episode_sets[partition] != expected:
            raise ValueError(f"{partition} episodes do not match their scenario-group assignment")
    if (
        manifest.get("expected_episodes") != len(scenario_groups)
        or manifest.get("partitioned_episodes") != len(assigned_episodes)
        or manifest.get("all_expected_partitioned") is not True
        or manifest.get("pairwise_disjoint") is not True
        or manifest.get("group_disjoint") is not True
    ):
        raise ValueError("Split manifest summary flags and counts are inconsistent")


def command_unimplemented(args: argparse.Namespace) -> int:
    print(
        f"{args.command} is unsupported in Milestone 1B; no experimental result was produced.",
        file=sys.stderr,
    )
    return 2


def command_plot(args: argparse.Namespace) -> int:
    config = load_yaml(args.config)
    output = Path(config.get("output_dir", "results"))
    frame = None
    csv_files = sorted(
        path for path in output.glob("nominal_seed_*.csv") if path.name.count(".") == 1
    )
    manifest_files = sorted(
        path
        for path in output.glob("*_manifest.json")
        if path.name != "generation_manifest.json"
    )
    if getattr(args, "episode_id", None):
        manifest_files = [
            path
            for path in manifest_files
            if isinstance(json.loads(path.read_text(encoding="utf-8")), dict)
            and json.loads(path.read_text(encoding="utf-8")).get("episode_id") == args.episode_id
        ]
        if not manifest_files:
            raise ValueError(f"No episode manifest matches requested ID {args.episode_id!r}")
    metadata = {}
    if manifest_files:
        metadata = json.loads(manifest_files[0].read_text(encoding="utf-8"))
        truth_path = Path(metadata.get("artifact_roles", {}).get("truth_csv", ""))
        if not truth_path.is_file():
            raise FileNotFoundError(f"Matching truth artifact is missing for {metadata['episode_id']}")
    elif csv_files:
        truth_path = csv_files[0]
    else:
        truth_path = None
    if truth_path is not None:
        import pandas as pd

        frame = pd.read_csv(truth_path)
    if frame is None or frame.empty:
        print("No nominal trajectory CSV found; run simulate first.", file=sys.stderr)
        return 2
    fig, ax = plt.subplots(figsize=(8, 6))
    ax.plot(frame["x_m"], frame["y_m"], label="nominal trajectory")
    ax.scatter([frame["x_m"].iloc[0]], [frame["y_m"].iloc[0]], marker="o", label="start")
    ax.scatter([frame["x_m"].iloc[-1]], [frame["y_m"].iloc[-1]], marker="x", label="end")
    scenario_meta = metadata.get("scenario", {})
    waypoints = scenario_meta.get("waypoints")
    goal = scenario_meta.get("goal")
    if waypoints:
        waypoint_x = [point[0] for point in waypoints]
        waypoint_y = [point[1] for point in waypoints]
        ax.plot(waypoint_x, waypoint_y, linestyle="--", label="reference")
    if goal:
        ax.scatter([goal[0]], [goal[1]], marker="*", s=100, label="goal")
    for obstacle in scenario_meta.get("obstacles", []):
        xmin, ymin, xmax, ymax = obstacle
        ax.add_patch(
            plt.Rectangle(
                (xmin, ymin),
                xmax - xmin,
                ymax - ymin,
                fill=True,
                alpha=0.25,
                edgecolor="red",
                facecolor="red",
            )
        )
    ax.set_aspect("equal")
    ax.set_xlabel("x (m)")
    ax.set_ylabel("y (m)")
    ax.grid(True)
    ax.legend()
    episode_id = getattr(args, "episode_id", None)
    filename = f"trajectory_{episode_id}.png" if episode_id else "nominal_trajectory.png"
    path = output / filename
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
    common.add_argument("--episode-id")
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
