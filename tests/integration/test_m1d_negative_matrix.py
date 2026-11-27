import csv
import hashlib
import json
import shutil
import sys
from pathlib import Path

import pyarrow as pa
import pyarrow.parquet as pq
import pytest

sys.path.insert(0, str(Path(__file__).parents[2] / "scripts"))

from validate_parquet_integrity import validate_episode

from secure_robot_navigation.cli import (
    _validate_episode_artifacts,
    load_nominal_vehicle,
    load_vehicle,
)
from secure_robot_navigation.data_schema import TABLE_FIELDS, arrow_schema
from secure_robot_navigation.simulation.runner import run_episode
from secure_robot_navigation.simulation.scenario import straight_scenario

ROLE_SUFFIXES = {
    "truth_csv": ".csv",
    "truth_parquet": ".parquet",
    "observations_csv": ".observations.csv",
    "observations_parquet": ".observations.parquet",
    "acquisition_csv": ".acquisition.csv",
    "acquisition_parquet": ".acquisition.parquet",
    "operational_csv": ".operational.csv",
    "operational_parquet": ".operational.parquet",
}

CASES = (
    "N01_missing_artifact",
    "N02_missing_hash",
    "N03_malformed_hash",
    "N04_hash_mismatch",
    "N05_missing_role",
    "N06_duplicate_artifact_path",
    "N07_manifest_path_list_mismatch",
    "N08_missing_schema_column",
    "N09_wrong_manifest_type",
    "N10_missing_nullability_schema",
    "N11_reordered_csv_header",
    "N12_missing_csv_column",
    "N13_wrong_parquet_type",
    "N14_duplicate_truth_tick",
    "N15_noncontiguous_truth_tick",
    "N16_wrong_episode_identifier",
    "N17_scenario_group_mismatch",
    "N18_duplicate_observation_tick",
    "N19_measurement_after_arrival",
    "N20_arrival_after_decision",
    "N21_inconsistent_observation_age",
    "N22_duplicate_acquisition_key",
    "N23_inconsistent_dropout_flags",
    "N24_configured_latency_mismatch",
    "N25_future_message_in_command",
)


@pytest.fixture(scope="module")
def base_episode(tmp_path_factory):
    root = tmp_path_factory.mktemp("negative-matrix-base")
    prefix = root / "episode"
    run_episode(
        straight_scenario(42),
        load_vehicle(),
        seed=42,
        duration_s=0.1,
        export_prefix=prefix,
        nominal_config=load_nominal_vehicle(),
    )
    return prefix.with_name(f"{prefix.name}_manifest.json")


def _copy_episode(base_manifest: Path, destination: Path) -> tuple[Path, dict]:
    destination.mkdir(parents=True, exist_ok=True)
    manifest = json.loads(base_manifest.read_text(encoding="utf-8"))
    old_roles = manifest["artifact_roles"]
    new_roles = {
        role: str(destination / ("episode" + suffix))
        for role, suffix in ROLE_SUFFIXES.items()
    }
    for role, old_path in old_roles.items():
        shutil.copyfile(old_path, new_roles[role])
    manifest["artifact_roles"] = new_roles
    manifest["artifact_paths"] = list(new_roles.values())
    manifest["artifact_sha256"] = {
        path: hashlib.sha256(Path(path).read_bytes()).hexdigest()
        for path in new_roles.values()
    }
    manifest_path = destination / "episode_manifest.json"
    manifest_path.write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    return manifest_path, manifest


def _refresh_hashes(manifest: dict) -> None:
    manifest["artifact_sha256"] = {
        path: hashlib.sha256(Path(path).read_bytes()).hexdigest()
        for path in manifest["artifact_paths"]
    }


def _write_rows(manifest: dict, table_name: str, rows: list[dict]) -> None:
    parquet_path = Path(manifest["artifact_roles"][f"{table_name}_parquet"])
    csv_path = Path(manifest["artifact_roles"][f"{table_name}_csv"])
    schema = arrow_schema(table_name)
    arrow_table = pa.Table.from_pylist(rows, schema=schema)
    pq.write_table(arrow_table, parquet_path)
    with csv_path.open("w", newline="", encoding="utf-8") as file:
        writer = csv.DictWriter(file, fieldnames=TABLE_FIELDS[table_name])
        writer.writeheader()
        for row in rows:
            writer.writerow(
                {
                    field: (
                        json.dumps(
                            row[field],
                            sort_keys=True,
                            separators=(",", ":"),
                            allow_nan=False,
                        )
                        if isinstance(row[field], (dict, list))
                        else ""
                        if row[field] is None
                        else row[field]
                    )
                    for field in TABLE_FIELDS[table_name]
                }
            )


def _rows(manifest: dict, table_name: str) -> list[dict]:
    path = manifest["artifact_roles"][f"{table_name}_parquet"]
    return pq.read_table(path).to_pylist()


def _mutate(case: str, manifest: dict) -> None:
    if case == "N01_missing_artifact":
        Path(manifest["artifact_roles"]["truth_csv"]).unlink()
        return
    if case == "N02_missing_hash":
        manifest["artifact_sha256"].pop(manifest["artifact_paths"][0])
        return
    if case == "N03_malformed_hash":
        manifest["artifact_sha256"][manifest["artifact_paths"][0]] = "sha256"
        return
    if case == "N04_hash_mismatch":
        manifest["artifact_sha256"][manifest["artifact_paths"][0]] = "0" * 64
        return
    if case == "N05_missing_role":
        manifest["artifact_roles"].pop("operational_csv")
        return
    if case == "N06_duplicate_artifact_path":
        manifest["artifact_roles"]["operational_csv"] = manifest["artifact_roles"]["truth_csv"]
        return
    if case == "N07_manifest_path_list_mismatch":
        manifest["artifact_paths"].pop()
        return
    if case == "N08_missing_schema_column":
        manifest["table_schemas"]["truth"]["columns"].remove("x_m")
        return
    if case == "N09_wrong_manifest_type":
        manifest["table_schemas"]["truth"]["dtypes"]["tick"] = "float64"
        return
    if case == "N10_missing_nullability_schema":
        manifest["table_schemas"]["truth"].pop("nullable")
        return
    if case in {"N11_reordered_csv_header", "N12_missing_csv_column"}:
        path = Path(manifest["artifact_roles"]["truth_csv"])
        with path.open(newline="", encoding="utf-8") as source:
            reader = csv.reader(source)
            rows = list(reader)
        if case == "N11_reordered_csv_header":
            order = list(range(len(rows[0])))
            order[0], order[1] = order[1], order[0]
            rows = [[row[index] for index in order] for row in rows]
        else:
            rows = [row[:-1] for row in rows]
        with path.open("w", newline="", encoding="utf-8") as output:
            csv.writer(output).writerows(rows)
        _refresh_hashes(manifest)
        return
    if case == "N13_wrong_parquet_type":
        path = Path(manifest["artifact_roles"]["truth_parquet"])
        table = pq.read_table(path)
        index = table.schema.get_field_index("tick")
        table = table.set_column(index, "tick", table.column("tick").cast(pa.float64()))
        pq.write_table(table, path)
        _refresh_hashes(manifest)
        return

    table_name = {
        "N14_duplicate_truth_tick": "truth",
        "N15_noncontiguous_truth_tick": "truth",
        "N16_wrong_episode_identifier": "truth",
        "N17_scenario_group_mismatch": "truth",
        "N18_duplicate_observation_tick": "observations",
        "N19_measurement_after_arrival": "observations",
        "N20_arrival_after_decision": "observations",
        "N21_inconsistent_observation_age": "observations",
        "N22_duplicate_acquisition_key": "acquisition",
        "N23_inconsistent_dropout_flags": "acquisition",
        "N24_configured_latency_mismatch": "acquisition",
        "N25_future_message_in_command": "acquisition",
    }[case]
    rows = _rows(manifest, table_name)
    if case == "N14_duplicate_truth_tick":
        rows[1]["tick"] = rows[0]["tick"]
    elif case == "N15_noncontiguous_truth_tick":
        rows[-1]["tick"] += 50
    elif case == "N16_wrong_episode_identifier":
        rows[0]["episode_id"] = "other-episode"
    elif case == "N17_scenario_group_mismatch":
        rows[0]["scenario_group"] = "other-group"
    elif case == "N18_duplicate_observation_tick":
        rows[1]["tick"] = rows[0]["tick"]
    elif case == "N19_measurement_after_arrival":
        rows[0]["gnss_measurement_time_s"] = rows[0]["gnss_arrival_time_s"] + 1.0
    elif case == "N20_arrival_after_decision":
        rows[0]["gnss_arrival_time_s"] = rows[0]["gnss_decision_time_s"] + 1.0
    elif case == "N21_inconsistent_observation_age":
        rows[0]["gnss_age_s"] = 10.0
    elif case == "N22_duplicate_acquisition_key":
        rows[1]["channel"] = rows[0]["channel"]
        rows[1]["sequence"] = rows[0]["sequence"]
    elif case == "N23_inconsistent_dropout_flags":
        row = next(item for item in rows if item["scheduled"])
        row["valid"] = False
        row["dropped"] = False
    elif case == "N24_configured_latency_mismatch":
        row = next(item for item in rows if item["channel"] == "gnss")
        row["arrival_time_s"] += 1.0
    elif case == "N25_future_message_in_command":
        operational_rows = _rows(manifest, "operational")
        ids = json.loads(operational_rows[0]["message_ids_used"])
        channel, sequence = next(
            (channel, sequence) for channel, sequence in ids.items() if sequence is not None
        )
        for row in rows:
            if row["channel"] == channel:
                row["arrival_time_s"] = row["measurement_time_s"] + 100.0
        manifest["sensor_parameters"].setdefault(channel, {})["latency_s"] = 100.0
        assert any(row["sequence"] == sequence for row in rows if row["channel"] == channel)
    _write_rows(manifest, table_name, rows)
    _refresh_hashes(manifest)


@pytest.mark.parametrize("case", CASES, ids=CASES)
def test_negative_integrity_matrix_rejects_hash_correct_and_invalid_inputs(
    case, base_episode, tmp_path
):
    manifest_path, manifest = _copy_episode(base_episode, tmp_path / case)
    _mutate(case, manifest)
    manifest_path.write_text(json.dumps(manifest, indent=2), encoding="utf-8")

    with pytest.raises((ValueError, TypeError, FileNotFoundError)):
        _validate_episode_artifacts(manifest)
    with pytest.raises((ValueError, TypeError, FileNotFoundError)):
        validate_episode(manifest_path, tmp_path / "decoded")
