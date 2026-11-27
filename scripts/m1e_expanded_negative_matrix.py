from __future__ import annotations

import argparse
import csv
import hashlib
import importlib.util
import json
import os
import re
import subprocess
import sys
from pathlib import Path

import pyarrow as pa
import pyarrow.parquet as pq
import yaml

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "scripts"))

from validate_parquet_integrity import validate_episode

from secure_robot_navigation.cli import (
    _validate_episode_artifacts,
    load_nominal_vehicle,
    load_vehicle,
)
from secure_robot_navigation.config import load_yaml
from secure_robot_navigation.data_schema import arrow_schema
from secure_robot_navigation.simulation.runner import run_episode
from secure_robot_navigation.simulation.scenario import (
    SCENARIO_FACTORIES,
    straight_scenario,
)

EXPECTED_REASONS = {
    "E-N01": r"CSV/Parquet|parquet.*(equivalent|match)|mismatch",
    "E-N02": r"CSV/Parquet|parquet.*(equivalent|match)|mismatch",
    "E-N03": r"CSV/Parquet|parquet.*(equivalent|match)|mismatch",
    "E-N04": r"authoritative|schema|type",
    "E-N05": r"authoritative|schema|column",
    "E-N06": r"authoritative|schema|ground_truth_x_m",
    "E-N07": r"CSV/Parquet|parquet.*(equivalent|match)|null|mismatch",
    "E-N08": r"CSV/Parquet|parquet.*(equivalent|match)|mismatch",
    "E-N09": r"LiDAR.*(ray|count|range)",
    "E-N10": r"truth.*timestamp|physical tick|unique|monotonic",
    "E-N11": r"episode",
    "E-N12": r"observation.*(timeline|tick|row)",
    "E-N13": r"CSV/Parquet|parquet.*(equivalent|match)|mismatch",
    "E-N14": r"parquet|magic|footer|file",
    "E-N15": r"receiver history|newly received|unknown.*sequence",
    "E-N16": r"missing.*artifact",
    "E-N17": r"hash every|hash.*exactly",
    "E-N18": r"(hash|SHA-256) mismatch",
    "E-N19": r"duplicate|duplicates",
    "E-N20": r"operational|oracle",
    "E-N22": r"non.?finite|NaN|Infinity",
    "E-N23": r"future|arrival|decision",
    "E-N24": r"authoritative|schema|column",
    "E-N25": r"truth.*timestamp|physical tick|monotonic",
}

MUTATIONS = {
    "E-N01": "Parquet-only observation GNSS numeric value increment",
    "E-N02": "Parquet-only observation GNSS measurement timestamp increment",
    "E-N03": "Parquet-only selected sequence changed to a future acquisition",
    "E-N04": "Parquet truth tick field cast from int64 to float64",
    "E-N05": "Parquet truth required x_m column removed",
    "E-N06": "Parquet observations include prohibited ground_truth_x_m",
    "E-N07": "Parquet-only null inserted for populated GNSS value",
    "E-N08": "Parquet-only LiDAR range element changed in place",
    "E-N09": "LiDAR range array shortened identically in CSV and Parquet",
    "E-N10": "Physical timestamp duplicated identically in CSV and Parquet",
    "E-N11": "Observation episode identifier changed in both representations",
    "E-N12": "Intermediate observation row removed from both representations",
    "E-N13": "Truth CSV x_m value changed while Parquet remained unchanged",
    "E-N14": "Truth Parquet bytes replaced by non-Parquet content with hash updated",
    "E-N15": "Unknown received GNSS sequence written to both representations",
    "E-N16": "Required truth Parquet artifact removed",
    "E-N17": "Required artifact digest removed from manifest",
    "E-N18": "Truth artifact digest deliberately mismatched",
    "E-N19": "Duplicate episode record submitted to CLI split",
    "E-N20": "Oracle episode submitted to operational CLI split",
    "E-N21": "Same scenario-group episodes passed through CLI group partitioning",
    "E-N22": "CSV-only Infinity inserted into truth numeric measurement",
    "E-N23": "Same future GNSS causal reference written to CSV and Parquet",
    "E-N24": "Prohibited operational ground-truth field and matching declaration added",
    "E-N25": "Invalid physical timestamp order written to CSV and Parquet",
}


def _load_matrix_helpers():
    path = ROOT / "tests/integration/test_m1d_negative_matrix.py"
    spec = importlib.util.spec_from_file_location("m1d_negative_matrix_helpers", path)
    if spec is None or spec.loader is None:
        raise RuntimeError(f"unable to load shared episode test helpers: {path}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _refresh_manifest(path: Path, manifest: dict, *, update_hashes: bool = True) -> None:
    if update_hashes:
        manifest["artifact_sha256"] = {
            artifact: hashlib.sha256(Path(artifact).read_bytes()).hexdigest()
            for artifact in manifest["artifact_paths"]
            if Path(artifact).is_file()
        }
    path.write_text(json.dumps(manifest, indent=2, allow_nan=False), encoding="utf-8")


def _read_csv(manifest: dict, table: str) -> tuple[list[str], list[dict[str, str]]]:
    path = Path(manifest["artifact_roles"][f"{table}_csv"])
    with path.open(newline="", encoding="utf-8") as source:
        reader = csv.DictReader(source)
        return list(reader.fieldnames or []), list(reader)


def _write_csv(
    manifest: dict,
    table: str,
    fields: list[str],
    rows: list[dict[str, object]],
) -> None:
    path = Path(manifest["artifact_roles"][f"{table}_csv"])
    with path.open("w", newline="", encoding="utf-8") as output:
        writer = csv.DictWriter(output, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)


def _write_parquet(manifest: dict, table: str, rows: list[dict]) -> None:
    pq.write_table(
        pa.Table.from_pylist(rows, schema=arrow_schema(table)),
        manifest["artifact_roles"][f"{table}_parquet"],
    )


def _future_gnss(acquisitions: list[dict]) -> dict:
    return next(
        row
        for row in acquisitions
        if row["channel"] == "gnss"
        and row["valid"]
        and row["scheduled"]
        and row["measurement_time_s"] > 0.0
    )


def _mutate(case_id: str, manifest_path: Path, manifest: dict, helpers) -> None:
    if case_id in {"E-N01", "E-N02", "E-N03", "E-N07", "E-N08"}:
        table = "observations"
        rows = pq.read_table(manifest["artifact_roles"][f"{table}_parquet"]).to_pylist()
        if case_id == "E-N01":
            row = next(item for item in rows if item["gnss_x_m"] is not None)
            row["gnss_x_m"] += 0.125
        elif case_id == "E-N02":
            row = next(item for item in rows if item["gnss_measurement_time_s"] is not None)
            row["gnss_measurement_time_s"] += 0.01
        elif case_id == "E-N03":
            acquisitions = pq.read_table(
                manifest["artifact_roles"]["acquisition_parquet"]
            ).to_pylist()
            row = next(item for item in rows if item["tick"] == 0)
            row["gnss_sequence"] = _future_gnss(acquisitions)["sequence"]
        elif case_id == "E-N07":
            row = next(item for item in rows if item["gnss_x_m"] is not None)
            row["gnss_x_m"] = None
        else:
            row = next(item for item in rows if item["lidar_valid"])
            ranges = json.loads(row["lidar_ranges"])
            ranges[0] = min(ranges[0] + 0.125, 7.9)
            row["lidar_ranges"] = json.dumps(ranges, separators=(",", ":"))
        _write_parquet(manifest, table, rows)
        return

    if case_id == "E-N04":
        path = Path(manifest["artifact_roles"]["truth_parquet"])
        table = pq.read_table(path)
        index = table.schema.get_field_index("tick")
        pq.write_table(
            table.set_column(index, "tick", table["tick"].cast(pa.float64())),
            path,
        )
        return
    if case_id == "E-N05":
        path = Path(manifest["artifact_roles"]["truth_parquet"])
        table = pq.read_table(path).drop(["x_m"])
        pq.write_table(table, path)
        return
    if case_id == "E-N06":
        path = Path(manifest["artifact_roles"]["observations_parquet"])
        table = pq.read_table(path).append_column(
            "ground_truth_x_m",
            pa.array([0.0] * pq.read_metadata(path).num_rows, type=pa.float64()),
        )
        pq.write_table(table, path)
        return
    if case_id == "E-N09":
        rows = helpers._rows(manifest, "observations")
        row = next(item for item in rows if item["lidar_valid"])
        ranges = json.loads(row["lidar_ranges"])
        row["lidar_ranges"] = json.dumps(ranges[:-1], separators=(",", ":"))
        helpers._write_rows(manifest, "observations", rows)
        return
    if case_id in {"E-N10", "E-N25"}:
        rows = helpers._rows(manifest, "truth")
        if case_id == "E-N10":
            rows[1]["timestamp_s"] = rows[0]["timestamp_s"]
        else:
            rows[1]["timestamp_s"] = -0.01
        helpers._write_rows(manifest, "truth", rows)
        return
    if case_id == "E-N11":
        rows = helpers._rows(manifest, "observations")
        rows[0]["episode_id"] = "different-episode"
        helpers._write_rows(manifest, "observations", rows)
        return
    if case_id == "E-N12":
        rows = helpers._rows(manifest, "observations")
        helpers._write_rows(
            manifest, "observations", [row for row in rows if row["tick"] != 1]
        )
        return
    if case_id == "E-N13":
        fields, rows = _read_csv(manifest, "truth")
        rows[1]["x_m"] = str(float(rows[1]["x_m"]) + 0.125)
        _write_csv(manifest, "truth", fields, rows)
        return
    if case_id == "E-N14":
        Path(manifest["artifact_roles"]["truth_parquet"]).write_bytes(
            b"not a parquet file\n"
        )
        return
    if case_id == "E-N15":
        rows = helpers._rows(manifest, "observations")
        rows[1]["gnss_received_sequence"] = 999_999
        helpers._write_rows(manifest, "observations", rows)
        return
    if case_id == "E-N16":
        Path(manifest["artifact_roles"]["truth_parquet"]).unlink()
        return
    if case_id == "E-N17":
        manifest["artifact_sha256"].pop(manifest["artifact_paths"][0])
        return
    if case_id == "E-N18":
        manifest["artifact_sha256"][manifest["artifact_paths"][0]] = "0" * 64
        return
    if case_id == "E-N22":
        fields, rows = _read_csv(manifest, "truth")
        rows[1]["x_m"] = "Infinity"
        _write_csv(manifest, "truth", fields, rows)
        return
    if case_id == "E-N23":
        observations = helpers._rows(manifest, "observations")
        acquisitions = helpers._rows(manifest, "acquisition")
        source = _future_gnss(acquisitions)
        row = observations[0]
        decision_time = row["decision_time_s"]
        row.update(
            {
                "gnss_sequence": source["sequence"],
                "gnss_received_sequence": source["sequence"],
                "gnss_measurement_time_s": source["measurement_time_s"],
                "gnss_arrival_time_s": source["arrival_time_s"],
                "gnss_age_s": decision_time - source["measurement_time_s"],
                "gnss_valid": True,
                "gnss_fresh": True,
                "gnss_stale": False,
                "gnss_status": "valid",
                "gnss_x_m": source["values"]["gnss_x_m"],
                "gnss_y_m": source["values"]["gnss_y_m"],
            }
        )
        helpers._write_rows(manifest, "observations", observations)
        return
    if case_id == "E-N24":
        table = "operational"
        parquet_path = Path(manifest["artifact_roles"][f"{table}_parquet"])
        parquet_table = pq.read_table(parquet_path).append_column(
            "ground_truth_x_m",
            pa.array([0.0] * pq.read_metadata(parquet_path).num_rows, type=pa.float64()),
        )
        pq.write_table(parquet_table, parquet_path)
        fields, rows = _read_csv(manifest, table)
        fields.append("ground_truth_x_m")
        for row in rows:
            row["ground_truth_x_m"] = "0.0"
        _write_csv(manifest, table, fields, rows)
        schema = manifest["table_schemas"][table]
        schema["columns"].append("ground_truth_x_m")
        schema["dtypes"]["ground_truth_x_m"] = "double"
        schema["arrow_types"]["ground_truth_x_m"] = "double"
        schema["nullable"]["ground_truth_x_m"] = True
        return
    raise ValueError(f"unsupported matrix case: {case_id}")


def _run_validator(name: str, manifest_path: Path, manifest: dict, output: Path):
    try:
        if name == "production_episode_validator":
            _validate_episode_artifacts(manifest)
        else:
            validate_episode(manifest_path, output)
    except (
        ValueError,
        TypeError,
        FileNotFoundError,
        pa.ArrowInvalid,
        pa.ArrowNotImplementedError,
    ) as error:
        return str(error), type(error).__name__, 1
    return "invalid dataset accepted", "", 0


def _run_split(
    work_dir: Path,
    generated: list[dict],
    *,
    config_path: Path,
) -> tuple[int, str]:
    output_dir = work_dir / "split-output"
    output_dir.mkdir(parents=True, exist_ok=True)
    generation_path = output_dir / "generation_manifest.json"
    generation_path.write_text(json.dumps(generated, indent=2), encoding="utf-8")
    split_path = output_dir / "split_manifest.json"
    config_path.write_text(
        yaml.safe_dump(
            {
                "seed": 42,
                "output_dir": str(output_dir),
                "split_manifest": str(split_path),
            }
        ),
        encoding="utf-8",
    )
    command = [
        sys.executable,
        "-m",
        "secure_robot_navigation.cli",
        "split",
        "--config",
        str(config_path),
    ]
    completed = subprocess.run(
        command,
        cwd=ROOT,
        env={**os.environ, "PYTHONPATH": str(ROOT / "src")},
        capture_output=True,
        text=True,
        check=False,
    )
    output = (completed.stdout + completed.stderr).strip()
    (work_dir / "split-command.log").write_text(
        f"$ {' '.join(command)}\nreturn_code={completed.returncode}\n{output}\n",
        encoding="utf-8",
    )
    return completed.returncode, output


def _episode_record(manifest_path: Path, manifest: dict) -> dict:
    return {
        "episode_id": manifest["episode_id"],
        "seed": manifest["seed"],
        "manifest_path": str(manifest_path.resolve()),
        "scenario_group": manifest["scenario_group"],
    }


def _record(
    case_id: str,
    validator: str,
    actual: str,
    error_type: str,
    return_code: int,
    original_hashes: dict,
    manifest: dict,
    evidence_path: Path,
    *,
    execution_kind: str = "function",
) -> dict:
    modified_hashes = {
        path: hashlib.sha256(Path(path).read_bytes()).hexdigest()
        for path in manifest["artifact_paths"]
        if Path(path).is_file()
    }
    expected = EXPECTED_REASONS.get(case_id, "successful group-isolated split")
    matches = (
        bool(re.search(expected, actual, re.IGNORECASE))
        if case_id != "E-N21"
        else return_code == 0
        and '"group_isolation_assertion": true' in actual
    )
    if case_id == "E-N21":
        reason = "CLI split completed; scenario-group partitions were disjoint"
    else:
        reason = actual
    return {
        "id": case_id,
        "test_function": (
            f"scripts/m1e_expanded_negative_matrix.py::run_matrix[{case_id}]"
        ),
        "mutation": MUTATIONS[case_id],
        "validation_path": validator,
        "expected_reason": expected,
        "actual_reason": reason,
        "exception_type": error_type,
        "execution_kind": execution_kind,
        "return_code": return_code,
        "original_artifact_hashes": json.dumps(original_hashes, sort_keys=True),
        "modified_artifact_hashes": json.dumps(modified_hashes, sort_keys=True),
        "evidence_reference": str(evidence_path),
        "status": "passed" if matches else "failed",
    }


def run_matrix(output_csv: Path, evidence_dir: Path) -> bool:
    helpers = _load_matrix_helpers()
    evidence_dir.mkdir(parents=True, exist_ok=False)
    base_prefix = evidence_dir / "positive-control" / "episode"
    base_prefix.parent.mkdir(parents=True)
    run_episode(
        straight_scenario(42),
        load_vehicle(),
        seed=42,
        duration_s=0.1,
        export_prefix=base_prefix,
        nominal_config=load_nominal_vehicle(),
    )
    base_manifest_path = base_prefix.with_name(f"{base_prefix.name}_manifest.json")
    base_manifest = json.loads(base_manifest_path.read_text(encoding="utf-8"))
    positive = []
    for validator in ("production_episode_validator", "standalone_parquet_validator"):
        actual, error_type, return_code = _run_validator(
            validator, base_manifest_path, base_manifest, evidence_dir / "positive-decoded"
        )
        positive.append(
            {
                "id": "POSITIVE_CONTROL",
                "test_function": "test_unmodified_episode_is_accepted",
                "mutation": "none; complete unmodified operational episode",
                "validation_path": validator,
                "expected_reason": "accept valid complete episode",
                "actual_reason": actual if return_code else "accepted",
                "exception_type": error_type,
                "execution_kind": "function",
                "return_code": return_code,
                "original_artifact_hashes": json.dumps(
                    base_manifest["artifact_sha256"], sort_keys=True
                ),
                "modified_artifact_hashes": json.dumps(
                    base_manifest["artifact_sha256"], sort_keys=True
                ),
                "evidence_reference": str(base_manifest_path),
                "status": "passed" if return_code == 0 else "failed",
            }
        )

    records = list(positive)
    for positive_id, channel, setting, duration in (
        ("POSITIVE_LATENCY", "lidar", ("latency_s", 0.1), 0.2),
        ("POSITIVE_DROPOUT", "lidar", ("dropout_probability", 1.0), 0.1),
        ("POSITIVE_STALE", "gnss", ("stale_limit_s", 0.01), 0.1),
    ):
        positive_dir = evidence_dir / positive_id
        positive_prefix = positive_dir / "episode"
        positive_dir.mkdir()
        sensor_config = load_yaml("configs/sensors.yaml")
        key, value = setting
        sensor_config[channel][key] = value
        run_episode(
            straight_scenario(73),
            load_vehicle(),
            seed=73,
            duration_s=duration,
            export_prefix=positive_prefix,
            nominal_config=load_nominal_vehicle(),
            sensor_config=sensor_config,
        )
        positive_manifest_path = positive_prefix.with_name(
            f"{positive_prefix.name}_manifest.json"
        )
        positive_manifest = json.loads(
            positive_manifest_path.read_text(encoding="utf-8")
        )
        for validator in (
            "production_episode_validator",
            "standalone_parquet_validator",
        ):
            actual, error_type, return_code = _run_validator(
                validator,
                positive_manifest_path,
                positive_manifest,
                positive_dir / f"decoded-{validator}",
            )
            records.append(
                {
                    "id": positive_id,
                    "test_function": (
                        "scripts/m1e_expanded_negative_matrix.py::run_matrix"
                        f"[{positive_id}]"
                    ),
                    "mutation": f"valid episode with {channel} {key}={value}",
                    "validation_path": validator,
                    "expected_reason": "accept legitimate latency/dropout/stale history",
                    "actual_reason": actual if return_code else "accepted",
                    "exception_type": error_type,
                    "execution_kind": "function",
                    "return_code": return_code,
                    "original_artifact_hashes": json.dumps(
                        positive_manifest["artifact_sha256"], sort_keys=True
                    ),
                    "modified_artifact_hashes": json.dumps(
                        positive_manifest["artifact_sha256"], sort_keys=True
                    ),
                    "evidence_reference": str(positive_manifest_path),
                    "status": "passed" if return_code == 0 else "failed",
                }
            )

    cases = [f"E-N{index:02d}" for index in range(1, 19)] + [
        "E-N22",
        "E-N23",
        "E-N24",
        "E-N25",
    ]
    for case_id in cases:
        case_dir = evidence_dir / case_id
        manifest_path, manifest = helpers._copy_episode(base_manifest_path, case_dir)
        original_hashes = dict(manifest["artifact_sha256"])
        _mutate(case_id, manifest_path, manifest, helpers)
        _refresh_manifest(
            manifest_path,
            manifest,
            update_hashes=case_id not in {"E-N16", "E-N17", "E-N18"},
        )
        for validator in ("production_episode_validator", "standalone_parquet_validator"):
            actual, error_type, return_code = _run_validator(
                validator, manifest_path, manifest, case_dir / f"decoded-{validator}"
            )
            records.append(
                _record(
                    case_id,
                    validator,
                    actual,
                    error_type,
                    return_code,
                    original_hashes,
                    manifest,
                    case_dir,
                )
            )

    split_dir = evidence_dir / "split-path"
    split_dir.mkdir()
    operational_manifest_path, operational_manifest = helpers._copy_episode(
        base_manifest_path, split_dir / "oracle-case"
    )
    original_hashes = dict(operational_manifest["artifact_sha256"])
    _refresh_manifest(operational_manifest_path, operational_manifest)
    entry = _episode_record(operational_manifest_path, operational_manifest)

    duplicate_dir = split_dir / "E-N19"
    duplicate_dir.mkdir()
    code, output = _run_split(
        duplicate_dir,
        [entry, entry],
        config_path=duplicate_dir / "release.yaml",
    )
    records.append(
        _record(
            "E-N19",
            "CLI split subprocess",
            output,
            "",
            code,
            original_hashes,
            operational_manifest,
            duplicate_dir / "split-command.log",
            execution_kind="process",
        )
    )

    oracle_dir = split_dir / "E-N20"
    oracle_dir.mkdir()
    oracle_manifest = dict(operational_manifest)
    oracle_manifest["controller_mode"] = "oracle"
    operational_manifest_path.write_text(
        json.dumps(oracle_manifest, indent=2), encoding="utf-8"
    )
    oracle_entry = _episode_record(operational_manifest_path, oracle_manifest)
    code, output = _run_split(
        oracle_dir,
        [oracle_entry],
        config_path=oracle_dir / "release.yaml",
    )
    records.append(
        _record(
            "E-N20",
            "CLI split subprocess",
            output,
            "",
            code,
            original_hashes,
            operational_manifest,
            oracle_dir / "split-command.log",
            execution_kind="process",
        )
    )

    group_dir = split_dir / "E-N21"
    group_dir.mkdir()
    generated = []
    split_manifest = {}
    selected_scenarios = (
        ("straight-a", SCENARIO_FACTORIES["straight"], 50),
        ("straight-b", SCENARIO_FACTORIES["straight"], 51),
        ("curved", SCENARIO_FACTORIES["curved"], 52),
        ("intersection", SCENARIO_FACTORIES["intersection"], 53),
    )
    for name, factory, seed in selected_scenarios:
        if len(generated) >= 4:
            break
        prefix = group_dir / f"episode-{name}"
        _result, _ = run_episode(
            factory(seed),
            load_vehicle(),
            seed=seed,
            duration_s=0.1,
            export_prefix=prefix,
            nominal_config=load_nominal_vehicle(),
        )
        episode_manifest_path = prefix.with_name(f"{prefix.name}_manifest.json")
        episode_manifest = json.loads(episode_manifest_path.read_text(encoding="utf-8"))
        generated.append(_episode_record(episode_manifest_path, episode_manifest))
        split_manifest[episode_manifest["episode_id"]] = episode_manifest["scenario_group"]
    if len(set(split_manifest.values())) < 3:
        raise RuntimeError("E-N21 requires three distinct generated scenario groups")
    code, output = _run_split(
        group_dir,
        generated,
        config_path=group_dir / "release.yaml",
    )
    split_json = group_dir / "split-output" / "split_manifest.json"
    if code == 0 and split_json.is_file():
        produced = json.loads(split_json.read_text(encoding="utf-8"))
        episode_partition = {
            episode_id: partition
            for partition in ("train", "val", "test")
            for episode_id in produced[partition]
        }
        groups: dict[str, set[str]] = {}
        for episode_id, scenario_group in produced["scenario_groups"].items():
            groups.setdefault(scenario_group, set()).add(episode_partition[episode_id])
        group_isolated = all(len(partitions) == 1 for partitions in groups.values())
        if not group_isolated:
            code = 1
            output += "\nscenario-group variants leaked across partitions"
        else:
            output += '\n{"group_isolation_assertion": true}'
        output += "\n" + json.dumps(produced, sort_keys=True)
    group_manifest = {
        "artifact_paths": [],
        "artifact_sha256": {},
    }
    records.append(
        _record(
            "E-N21",
            "CLI split subprocess and group-isolation assertion",
            output,
            "",
            code,
            {},
            group_manifest,
            group_dir / "split-command.log",
            execution_kind="process",
        )
    )

    for case_id in ("E-N19", "E-N20"):
        if case_id not in EXPECTED_REASONS:
            raise RuntimeError(f"missing expected rejection reason for {case_id}")
    if {record["id"] for record in records if record["id"].startswith("E-N")} != {
        f"E-N{index:02d}" for index in range(1, 26)
    }:
        raise RuntimeError("expanded negative matrix is incomplete")

    output_csv.parent.mkdir(parents=True, exist_ok=True)
    fields = (
        "id",
        "test_function",
        "mutation",
        "validation_path",
        "expected_reason",
        "actual_reason",
        "exception_type",
        "execution_kind",
        "return_code",
        "original_artifact_hashes",
        "modified_artifact_hashes",
        "evidence_reference",
        "status",
    )
    with output_csv.open("w", newline="", encoding="utf-8") as output:
        writer = csv.DictWriter(output, fieldnames=fields)
        writer.writeheader()
        writer.writerows(records)
    failed = [record for record in records if record["status"] != "passed"]
    passed_cases = {
        row["id"] for row in records if row["id"].startswith("E-N") and row["status"] == "passed"
    }
    print(
        f"E-N01–E-N25: {len(passed_cases)}/25 cases passed; "
        f"{len(failed)} evidence rows failed."
    )
    return not failed and len(records) == 55


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Execute the exact restored Milestone 1E E-N01–E-N25 matrix."
    )
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--evidence-dir", type=Path, required=True)
    arguments = parser.parse_args()
    if not run_matrix(arguments.output.resolve(), arguments.evidence_dir.resolve()):
        raise SystemExit(1)
    print(f"PASS: expanded negative matrix evidence written to {arguments.output}")


if __name__ == "__main__":
    main()
