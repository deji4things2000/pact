from __future__ import annotations

import argparse
import csv
import hashlib
import importlib.util
import json
import re
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "scripts"))

from validate_parquet_integrity import validate_episode

from secure_robot_navigation.cli import (
    _validate_episode_artifacts,
    load_nominal_vehicle,
    load_vehicle,
)
from secure_robot_navigation.simulation.runner import run_episode
from secure_robot_navigation.simulation.scenario import straight_scenario


def _load_negative_matrix():
    path = ROOT / "tests/integration/test_m1d_negative_matrix.py"
    spec = importlib.util.spec_from_file_location("m1d_negative_matrix", path)
    if spec is None or spec.loader is None:
        raise RuntimeError(f"unable to load existing negative matrix: {path}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _semantic_mutations(module, manifest: dict, case: str) -> None:
    if case in {"S01_operational_lidar_array", "S01b_operational_lidar_range"}:
        rows = module._rows(manifest, "observations")
        row = next(item for item in rows if item["lidar_valid"])
        ranges = [1.0, 2.0] if case == "S01_operational_lidar_array" else [-0.01] + [1.0] * 35
        row["lidar_ranges"] = json.dumps(ranges)
        module._write_rows(manifest, "observations", rows)
    elif case == "S02_acquisition_lidar_array":
        rows = module._rows(manifest, "acquisition")
        row = next(
            item
            for item in rows
            if item["channel"] == "lidar" and item["valid"]
        )
        row["values"]["lidar_ranges"] = [1.0, 2.0]
        module._write_rows(manifest, "acquisition", rows)
    elif case == "S03_unknown_selected_sequence":
        rows = module._rows(manifest, "observations")
        rows[0]["lidar_sequence"] = 999_999
        module._write_rows(manifest, "observations", rows)
    elif case == "S04_missing_observation_tick":
        rows = module._rows(manifest, "observations")
        module._write_rows(
            manifest, "observations", [row for row in rows if row["tick"] != 1]
        )
    elif case == "S05_negative_command_interval":
        rows = module._rows(manifest, "operational")
        rows[0]["command_application_end_s"] = (
            rows[0]["command_application_start_s"] - 0.01
        )
        module._write_rows(manifest, "operational", rows)
    elif case == "S06_contradictory_freshness":
        rows = module._rows(manifest, "observations")
        rows[0].update(
            {
                "gnss_valid": True,
                "gnss_fresh": True,
                "gnss_stale": True,
                "gnss_status": "stale",
            }
        )
        module._write_rows(manifest, "observations", rows)
    else:
        raise ValueError(f"unknown semantic evidence case {case}")
    module._refresh_hashes(manifest)


_EXPECTED_REASONS = {
    "N01_missing_artifact": r"missing episode artifact|missing artifact",
    "N02_missing_hash": r"hash every exact artifact|hash.*exactly once",
    "N03_malformed_hash": r"sha-256 mismatch|malformed.*hash|hash",
    "N04_hash_mismatch": r"hash mismatch|sha-256 mismatch",
    "N05_missing_role": r"artifact roles|exact artifact roles",
    "N06_duplicate_artifact_path": r"unique|duplicate|unexpected path|exact artifact roles",
    "N07_manifest_path_list_mismatch": r"path list|artifact path",
    "N08_missing_schema_column": r"schema|column",
    "N09_wrong_manifest_type": r"type|schema",
    "N10_missing_nullability_schema": r"schema|nullable",
    "N11_reordered_csv_header": r"header|column order",
    "N12_missing_csv_column": r"header|column",
    "N13_wrong_parquet_type": r"schema|type",
    "N14_duplicate_truth_tick": r"tick|truth",
    "N15_noncontiguous_truth_tick": r"tick|truth",
    "N16_wrong_episode_identifier": r"episode",
    "N17_scenario_group_mismatch": r"scenario group",
    "N18_duplicate_observation_tick": r"observation|tick",
    "N19_measurement_after_arrival": r"measurement|arrival|timestamp",
    "N20_arrival_after_decision": r"arrival|decision|future",
    "N21_inconsistent_observation_age": r"age",
    "N22_duplicate_acquisition_key": r"duplicate|acquisition",
    "N23_inconsistent_dropout_flags": r"validity|dropout|acquisition",
    "N24_configured_latency_mismatch": r"latency|timing|future arrival",
    "N25_future_message_in_command": r"future|arrival",
    "S01_operational_lidar_array": r"lidar.*ray|lidar.*range",
    "S01b_operational_lidar_range": r"lidar.*finite|lidar.*range",
    "S02_acquisition_lidar_array": r"lidar.*ray|lidar.*range",
    "S03_unknown_selected_sequence": r"unknown.*(acquisition|sensor).*sequence|sequence.*unknown",
    "S04_missing_observation_tick": r"observation.*(complete|tick|timeline)",
    "S05_negative_command_interval": r"command.*interval",
    "S06_contradictory_freshness": r"freshness|stale|validity",
}


def _hashes(manifest: dict) -> dict[str, str]:
    return {
        role: hashlib.sha256(Path(path).read_bytes()).hexdigest()
        for role, path in manifest["artifact_roles"].items()
        if Path(path).is_file()
    }


def run_negative_evidence(output: Path) -> bool:
    module = _load_negative_matrix()
    rows = []
    with tempfile.TemporaryDirectory(prefix="m1e-negative-") as temporary:
        root = Path(temporary)
        base_prefix = root / "base" / "episode"
        base_prefix.parent.mkdir()
        run_episode(
            straight_scenario(42),
            load_vehicle(),
            seed=42,
            duration_s=0.1,
            export_prefix=base_prefix,
            nominal_config=load_nominal_vehicle(),
        )
        base_manifest = base_prefix.with_name(f"{base_prefix.name}_manifest.json")
        positive_manifest = json.loads(base_manifest.read_text(encoding="utf-8"))
        for validator_name in ("production_split", "standalone_parquet"):
            if validator_name == "production_split":
                _validate_episode_artifacts(positive_manifest)
            else:
                validate_episode(
                    base_manifest, root / "decoded" / "positive-control"
                )
            rows.append(
                {
                    "test_id": "POSITIVE_CONTROL",
                    "mutation": "unmodified episode accepted",
                    "validator": validator_name,
                    "expected_reason": "accept valid complete episode",
                    "actual_reason": "accepted",
                    "exception_type": "",
                    "return_code": 0,
                    "original_artifact_sha256": json.dumps(
                        positive_manifest["artifact_sha256"], sort_keys=True
                    ),
                    "modified_artifact_sha256": json.dumps(
                        positive_manifest["artifact_sha256"], sort_keys=True
                    ),
                    "status": "passed",
                }
            )
        cases = [
            (case, "existing manifest/artifact negative control")
            for case in module.CASES
        ] + [
            (case, "Milestone 1E semantic mutation")
            for case in (
                "S01_operational_lidar_array",
                "S01b_operational_lidar_range",
                "S02_acquisition_lidar_array",
                "S03_unknown_selected_sequence",
                "S04_missing_observation_tick",
                "S05_negative_command_interval",
                "S06_contradictory_freshness",
            )
        ]
        for case, description in cases:
            manifest_path, manifest = module._copy_episode(
                base_manifest, root / case
            )
            original_hashes = _hashes(manifest)
            if case.startswith("S"):
                _semantic_mutations(module, manifest, case)
            else:
                module._mutate(case, manifest)
            manifest_path.write_text(json.dumps(manifest, indent=2), encoding="utf-8")
            modified_hashes = _hashes(manifest)
            expected_reason = _EXPECTED_REASONS[case]
            for validator_name in ("production_split", "standalone_parquet"):
                try:
                    if validator_name == "production_split":
                        _validate_episode_artifacts(manifest)
                    else:
                        validate_episode(manifest_path, root / "decoded" / case)
                except (ValueError, TypeError, FileNotFoundError) as error:
                    accepted_expected_reason = bool(
                        re.search(expected_reason, str(error), re.IGNORECASE)
                    )
                    rows.append(
                        {
                            "test_id": case,
                            "mutation": description,
                            "validator": validator_name,
                            "expected_reason": expected_reason,
                            "actual_reason": str(error),
                            "exception_type": type(error).__name__,
                            "return_code": 1,
                            "original_artifact_sha256": json.dumps(
                                original_hashes, sort_keys=True
                            ),
                            "modified_artifact_sha256": json.dumps(
                                modified_hashes, sort_keys=True
                            ),
                            "status": (
                                "passed"
                                if accepted_expected_reason
                                else "failed_unrelated_rejection"
                            ),
                        }
                    )
                else:
                    rows.append(
                        {
                            "test_id": case,
                            "mutation": description,
                            "validator": validator_name,
                            "expected_reason": expected_reason,
                            "actual_reason": "invalid dataset accepted",
                            "exception_type": "",
                            "return_code": 0,
                            "original_artifact_sha256": json.dumps(
                                original_hashes, sort_keys=True
                            ),
                            "modified_artifact_sha256": json.dumps(
                                modified_hashes, sort_keys=True
                            ),
                            "status": "failed_invalid_dataset_accepted",
                        }
                    )

    output.parent.mkdir(parents=True, exist_ok=True)
    with output.open("w", newline="", encoding="utf-8") as file:
        writer = csv.DictWriter(
            file,
            fieldnames=(
                "test_id",
                "mutation",
                "validator",
                "expected_reason",
                "actual_reason",
                "exception_type",
                "return_code",
                "original_artifact_sha256",
                "modified_artifact_sha256",
                "status",
            ),
        )
        writer.writeheader()
        writer.writerows(rows)
    return len(rows) == 66 and all(row["status"] == "passed" for row in rows)


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Record actual production and standalone negative validation outcomes."
    )
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    if not run_negative_evidence(args.output):
        raise SystemExit(1)
    print(f"PASS: wrote {args.output}")


if __name__ == "__main__":
    main()
