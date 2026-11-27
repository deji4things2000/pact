from __future__ import annotations

import csv
import hashlib
import json
import re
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
from secure_robot_navigation.config import load_yaml
from secure_robot_navigation.data_schema import (
    TABLE_FIELDS,
    arrow_schema,
    classify_field,
)
from secure_robot_navigation.simulation.runner import run_episode
from secure_robot_navigation.simulation.scenario import straight_scenario


@pytest.fixture
def exported_episode(tmp_path):
    prefix = tmp_path / "episode"
    run_episode(
        straight_scenario(42),
        load_vehicle(),
        seed=42,
        duration_s=0.1,
        export_prefix=prefix,
        nominal_config=load_nominal_vehicle(),
    )
    manifest_path = prefix.with_name(f"{prefix.name}_manifest.json")
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    return manifest_path, manifest


def _read_rows(manifest: dict, table_name: str) -> list[dict]:
    path = manifest["artifact_roles"][f"{table_name}_parquet"]
    return pq.read_table(path).to_pylist()


def _write_rows(manifest: dict, table_name: str, rows: list[dict]) -> None:
    parquet_path = Path(manifest["artifact_roles"][f"{table_name}_parquet"])
    csv_path = Path(manifest["artifact_roles"][f"{table_name}_csv"])
    pq.write_table(pa.Table.from_pylist(rows, schema=arrow_schema(table_name)), parquet_path)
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
                        else "" if row[field] is None else row[field]
                    )
                    for field in TABLE_FIELDS[table_name]
                }
            )


def _persist_manifest(manifest_path: Path, manifest: dict) -> None:
    manifest["artifact_sha256"] = {
        path: hashlib.sha256(Path(path).read_bytes()).hexdigest()
        for path in manifest["artifact_paths"]
    }
    manifest_path.write_text(json.dumps(manifest, indent=2), encoding="utf-8")


def _assert_both_validators_reject(
    manifest_path: Path, manifest: dict, expected_message: str, output_dir: Path
) -> None:
    failures = []
    for validate in (
        lambda: _validate_episode_artifacts(manifest),
        lambda: validate_episode(manifest_path, output_dir),
    ):
        try:
            validate()
        except ValueError as error:
            assert re.search(expected_message, str(error), re.IGNORECASE)
            failures.append(error)
        else:
            failures.append(None)
    assert all(failure is not None for failure in failures)


def test_s01_rejects_invalid_operational_lidar_array(exported_episode, tmp_path):
    manifest_path, manifest = exported_episode
    observations = _read_rows(manifest, "observations")
    row = next(item for item in observations if item["lidar_valid"])
    row["lidar_ranges"] = json.dumps([1.0, 2.0])
    _write_rows(manifest, "observations", observations)
    _persist_manifest(manifest_path, manifest)

    _assert_both_validators_reject(
        manifest_path, manifest, "lidar.*ray|lidar.*range", tmp_path / "decoded"
    )


@pytest.mark.parametrize(
    "invalid_ranges",
    [
        [float("nan")] + [1.0] * 35,
        [-0.01] + [1.0] * 35,
        [8.01] + [1.0] * 35,
        ["bad"] + [1.0] * 35,
        [],
        [1.0],
        [1.0] * 37,
    ],
    ids=[
        "nan",
        "negative",
        "above-configured-maximum",
        "wrong-element-type",
        "zero-rays",
        "one-ray",
        "oversized",
    ],
)
def test_s01_rejects_invalid_operational_lidar_values(
    exported_episode, tmp_path, invalid_ranges
):
    manifest_path, manifest = exported_episode
    observations = _read_rows(manifest, "observations")
    row = next(item for item in observations if item["lidar_valid"])
    row["lidar_ranges"] = json.dumps(invalid_ranges)
    _write_rows(manifest, "observations", observations)
    _persist_manifest(manifest_path, manifest)

    _assert_both_validators_reject(
        manifest_path,
        manifest,
        "lidar.*(finite|range|ray)",
        tmp_path / "decoded",
    )


def test_s02_rejects_invalid_clean_acquisition_lidar_array(exported_episode, tmp_path):
    manifest_path, manifest = exported_episode
    acquisition = _read_rows(manifest, "acquisition")
    row = next(
        item
        for item in acquisition
        if item["channel"] == "lidar" and item["valid"]
    )
    row["values"]["lidar_ranges"] = [1.0, 2.0]
    _write_rows(manifest, "acquisition", acquisition)
    _persist_manifest(manifest_path, manifest)

    _assert_both_validators_reject(
        manifest_path, manifest, "lidar.*ray|lidar.*range", tmp_path / "decoded"
    )


def test_s03_rejects_unknown_selected_sensor_sequence(exported_episode, tmp_path):
    manifest_path, manifest = exported_episode
    observations = _read_rows(manifest, "observations")
    observations[0]["lidar_sequence"] = 999_999
    _write_rows(manifest, "observations", observations)
    _persist_manifest(manifest_path, manifest)

    _assert_both_validators_reject(
        manifest_path, manifest, "unknown.*(acquisition|sensor).*sequence|sequence.*unknown",
        tmp_path / "decoded",
    )


def test_s04_rejects_missing_intermediate_observation_tick(exported_episode, tmp_path):
    manifest_path, manifest = exported_episode
    observations = _read_rows(manifest, "observations")
    observations = [row for row in observations if row["tick"] != 1]
    _write_rows(manifest, "observations", observations)
    _persist_manifest(manifest_path, manifest)

    _assert_both_validators_reject(
        manifest_path,
        manifest,
        "observation.*(complete|tick|timeline)|decision_time.*monotonic",
        tmp_path / "decoded",
    )


@pytest.mark.parametrize(
    "mutation",
    ["missing_initial", "missing_terminal", "reordered", "duplicate"],
)
def test_s04_rejects_incomplete_or_reordered_observation_timeline(
    exported_episode, tmp_path, mutation
):
    manifest_path, manifest = exported_episode
    observations = _read_rows(manifest, "observations")
    if mutation == "missing_initial":
        observations = [row for row in observations if row["tick"] != 0]
    elif mutation == "missing_terminal":
        observations = [row for row in observations if row["tick"] != 2]
    elif mutation == "reordered":
        observations.reverse()
    else:
        observations[-1]["tick"] = observations[0]["tick"]
    _write_rows(manifest, "observations", observations)
    _persist_manifest(manifest_path, manifest)

    _assert_both_validators_reject(
        manifest_path,
        manifest,
        "observation.*(complete|tick|timeline)|decision_time.*monotonic",
        tmp_path / "decoded",
    )


def test_s05_rejects_negative_command_application_interval(exported_episode, tmp_path):
    manifest_path, manifest = exported_episode
    operational = _read_rows(manifest, "operational")
    operational[0]["command_application_end_s"] = (
        operational[0]["command_application_start_s"] - 0.01
    )
    _write_rows(manifest, "operational", operational)
    _persist_manifest(manifest_path, manifest)

    _assert_both_validators_reject(
        manifest_path, manifest, "command.*interval", tmp_path / "decoded"
    )


def test_s06_rejects_contradictory_sensor_freshness_flags(exported_episode, tmp_path):
    manifest_path, manifest = exported_episode
    observations = _read_rows(manifest, "observations")
    observations[0].update(
        {
            "gnss_valid": True,
            "gnss_fresh": True,
            "gnss_stale": True,
            "gnss_status": "stale",
        }
    )
    _write_rows(manifest, "observations", observations)
    _persist_manifest(manifest_path, manifest)

    _assert_both_validators_reject(
        manifest_path, manifest, "freshness|stale|validity", tmp_path / "decoded"
    )


@pytest.mark.parametrize("contradiction", ["fresh-status", "missing-value", "invalid-value"])
def test_s06_rejects_freshness_and_missingness_contradictions(
    exported_episode, tmp_path, contradiction
):
    manifest_path, manifest = exported_episode
    observations = _read_rows(manifest, "observations")
    row = observations[0]
    if contradiction == "fresh-status":
        row["gnss_fresh"] = False
    elif contradiction == "missing-value":
        row["gnss_x_m"] = None
    else:
        row["gnss_valid"] = False
    _write_rows(manifest, "observations", observations)
    _persist_manifest(manifest_path, manifest)

    _assert_both_validators_reject(
        manifest_path,
        manifest,
        "freshness|validity|missing|selected.*value.*acquisition",
        tmp_path / "decoded",
    )


def test_positive_control_accepts_valid_episode(exported_episode, tmp_path):
    manifest_path, manifest = exported_episode
    _validate_episode_artifacts(manifest)
    report = validate_episode(manifest_path, tmp_path / "decoded")
    assert report["status"] == "passed"
    assert report["semantic_validation"]["causal_checks_passed"] is True


def test_rejects_selected_sensor_value_that_differs_from_acquisition(
    exported_episode, tmp_path
):
    manifest_path, manifest = exported_episode
    observations = _read_rows(manifest, "observations")
    row = next(item for item in observations if item["gnss_valid"])
    row["gnss_x_m"] += 1.0
    _write_rows(manifest, "observations", observations)
    _persist_manifest(manifest_path, manifest)

    _assert_both_validators_reject(
        manifest_path,
        manifest,
        "selected.*gnss.*value.*acquisition",
        tmp_path / "decoded",
    )


def test_rejects_selected_sensor_measurement_time_mismatch(exported_episode, tmp_path):
    manifest_path, manifest = exported_episode
    observations = _read_rows(manifest, "observations")
    row = next(item for item in observations if item["gnss_sequence"] is not None)
    row["gnss_measurement_time_s"] -= 0.01
    row["gnss_age_s"] += 0.01
    _write_rows(manifest, "observations", observations)
    _persist_manifest(manifest_path, manifest)

    _assert_both_validators_reject(
        manifest_path,
        manifest,
        "selected.*gnss.*sequence.*timestamps",
        tmp_path / "decoded",
    )


def test_rejects_command_reference_different_from_decision_observation(
    exported_episode, tmp_path
):
    manifest_path, manifest = exported_episode
    operational = _read_rows(manifest, "operational")
    ids = json.loads(operational[0]["message_ids_used"])
    channel = next(name for name, sequence in ids.items() if sequence is not None)
    ids[channel] = None
    operational[0]["message_ids_used"] = json.dumps(ids, sort_keys=True)
    _write_rows(manifest, "operational", operational)
    _persist_manifest(manifest_path, manifest)

    _assert_both_validators_reject(
        manifest_path,
        manifest,
        "operational.*message reference",
        tmp_path / "decoded",
    )


def test_rejects_duplicate_fresh_gnss_message_after_hold(exported_episode, tmp_path):
    manifest_path, manifest = exported_episode
    observations = _read_rows(manifest, "observations")
    held = observations[1]
    assert held["gnss_sequence"] is not None
    assert held["gnss_received_sequence"] is None
    assert held["gnss_fresh"] is False
    held.update(
        {
            "gnss_received_sequence": held["gnss_sequence"],
            "gnss_fresh": True,
            "gnss_status": "valid",
        }
    )
    _write_rows(manifest, "observations", observations)
    _persist_manifest(manifest_path, manifest)

    _assert_both_validators_reject(
        manifest_path,
        manifest,
        "duplicate|repeated|receiver history|new delivery",
        tmp_path / "decoded",
    )


@pytest.mark.parametrize(
    ("tick", "age_s", "valid", "fresh", "stale", "status"),
    [
        (10, 0.5, True, False, False, "held"),
        (12, 0.6, False, False, True, "stale"),
        (2, 0.1, True, False, False, "held"),
        (3, 0.15, False, False, True, "stale"),
    ],
    ids=[
        "inclusive-essential-age-boundary",
        "expired-essential-age",
        "inclusive-channel-age-boundary",
        "expired-channel-age",
    ],
)
def test_freshness_uses_inclusive_effective_age_limit(
    tmp_path, tick, age_s, valid, fresh, stale, status
):
    prefix = tmp_path / "age-boundary"
    sensor_config = load_yaml("configs/sensors.yaml")
    sensor_config["gnss"]["rate_hz"] = 1.0 if age_s >= 0.5 else 2.0
    if age_s < 0.5:
        sensor_config["gnss"]["stale_limit_s"] = 0.1
    run_episode(
        straight_scenario(42),
        load_vehicle(),
        seed=42,
        duration_s=1.0,
        export_prefix=prefix,
        nominal_config=load_nominal_vehicle(),
        sensor_config=sensor_config,
    )
    manifest_path = prefix.with_name(f"{prefix.name}_manifest.json")
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    observations = _read_rows(manifest, "observations")
    acquisition = _read_rows(manifest, "acquisition")
    source = next(
        row
        for row in acquisition
        if row["channel"] == "gnss" and row["measurement_time_s"] == 0.0
    )
    row = observations[tick]
    row.update(
        {
            "gnss_sequence": source["sequence"],
            "gnss_measurement_time_s": source["measurement_time_s"],
            "gnss_arrival_time_s": source["arrival_time_s"],
            "gnss_age_s": age_s,
            "gnss_valid": valid,
            "gnss_fresh": fresh,
            "gnss_stale": stale,
            "gnss_status": status,
            "gnss_x_m": (
                source["values"]["gnss_x_m"] if valid else None
            ),
            "gnss_y_m": (
                source["values"]["gnss_y_m"] if valid else None
            ),
        }
    )
    operational = _read_rows(manifest, "operational")
    ids = json.loads(operational[tick]["message_ids_used"])
    ids["gnss"] = source["sequence"]
    operational[tick]["message_ids_used"] = json.dumps(ids, sort_keys=True)
    _write_rows(manifest, "observations", observations)
    _write_rows(manifest, "operational", operational)
    _persist_manifest(manifest_path, manifest)

    _validate_episode_artifacts(manifest)
    report = validate_episode(manifest_path, tmp_path / "decoded")
    assert report["semantic_validation"]["causal_checks_passed"] is True


def test_feature_classification_excludes_audit_and_queue_knowledge():
    assert classify_field("operational", "message_ids_used") == "operational_identifier"
    assert classify_field("observations", "lidar_sequence") == "operational_identifier"
    assert classify_field("observations", "gnss_status") == "operational_audit_field"
    assert classify_field("observations", "gnss_fresh") == "approved_operational_feature"
    assert classify_field("operational", "intended_accel_m_s2") == (
        "approved_operational_feature"
    )
