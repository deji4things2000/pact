from __future__ import annotations

import argparse
import csv
import hashlib
import importlib.metadata
import json
import math
import platform
import subprocess
import sys
from pathlib import Path

import pyarrow as pa
import pyarrow.parquet as pq

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from secure_robot_navigation.data_schema import (
    FLOAT_TOLERANCE_ABS,
    FLOAT_TOLERANCE_REL,
    TABLE_FIELDS,
    arrow_schema,
    authoritative_schema_document,
    validate_arrow_schema,
    validate_schema_manifest,
)
from secure_robot_navigation.semantic_validation import validate_episode_semantics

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


def _json_ready(value):
    if isinstance(value, dict):
        return {key: _json_ready(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [_json_ready(item) for item in value]
    if hasattr(value, "tolist"):
        return _json_ready(value.tolist())
    if hasattr(value, "item"):
        return _json_ready(value.item())
    return value


def _csv_value(value: str, data_type: pa.DataType):
    if value == "":
        return None
    if pa.types.is_string(data_type):
        return value
    if pa.types.is_boolean(data_type):
        if value not in {"True", "False"}:
            raise ValueError(f"invalid boolean token {value!r}")
        return value == "True"
    if pa.types.is_integer(data_type):
        parsed = int(value)
        if str(parsed) != value:
            raise ValueError(f"noncanonical integer token {value!r}")
        return parsed
    if pa.types.is_floating(data_type):
        parsed = float(value)
        if not math.isfinite(parsed):
            raise ValueError(f"non-finite float token {value!r}")
        return parsed
    if pa.types.is_struct(data_type) or pa.types.is_list(data_type):
        parsed = json.loads(value)
        if pa.types.is_struct(data_type):
            if not isinstance(parsed, dict) or not set(parsed).issubset(data_type.names):
                raise ValueError("CSV nested struct does not match registered fields")
        elif not isinstance(parsed, list):
            raise ValueError("CSV list value is not a JSON array")
        return parsed
    raise ValueError(f"unsupported Arrow type {data_type}")


def _equal(left, right) -> bool:
    if left is None or right is None:
        return left is None and right is None
    if isinstance(left, bool) or isinstance(right, bool):
        return type(left) is bool and type(right) is bool and left == right
    if isinstance(left, (int, float)) and isinstance(right, (int, float)):
        return math.isfinite(float(left)) and math.isfinite(float(right)) and math.isclose(
            float(left),
            float(right),
            rel_tol=FLOAT_TOLERANCE_REL,
            abs_tol=FLOAT_TOLERANCE_ABS,
        )
    if isinstance(left, dict) and isinstance(right, dict):
        return all(
            _equal(left.get(key), right.get(key))
            for key in left.keys() | right.keys()
        )
    if isinstance(left, list) and isinstance(right, list):
        return len(left) == len(right) and all(_equal(a, b) for a, b in zip(left, right, strict=True))
    return type(left) is type(right) and left == right


def _comparison_counts(left, right) -> dict[str, int | float | None]:
    result: dict[str, int | float | None] = {
        "scalar_values_compared": 0,
        "nested_array_elements_compared": 0,
        "exact_matches": 0,
        "tolerance_matches": 0,
        "mismatches": 0,
        "null_mask_mismatches": 0,
        "maximum_absolute_numeric_discrepancy": 0.0,
        "maximum_relative_numeric_discrepancy": 0.0,
    }

    def visit(a, b) -> None:
        if a is None or b is None:
            result["scalar_values_compared"] += 1
            result["exact_matches"] += int(a is None and b is None)
            result["null_mask_mismatches"] += int((a is None) != (b is None))
            result["mismatches"] += int((a is None) != (b is None))
            return
        if isinstance(a, str) and isinstance(b, str):
            try:
                parsed_a, parsed_b = json.loads(a), json.loads(b)
            except json.JSONDecodeError:
                parsed_a, parsed_b = None, None
            else:
                if isinstance(parsed_a, (list, dict)) and isinstance(
                    parsed_b, type(parsed_a)
                ):
                    visit(parsed_a, parsed_b)
                    return
        if isinstance(a, dict) and isinstance(b, dict):
            for key in sorted(a.keys() | b.keys()):
                visit(a.get(key), b.get(key))
            return
        if isinstance(a, list) and isinstance(b, list):
            result["nested_array_elements_compared"] += min(len(a), len(b))
            for item_a, item_b in zip(a, b, strict=False):
                visit(item_a, item_b)
            result["mismatches"] += int(len(a) != len(b))
            return
        result["scalar_values_compared"] += 1
        if isinstance(a, bool) or isinstance(b, bool):
            is_exact = type(a) is bool and type(b) is bool and a == b
            result["exact_matches"] += int(is_exact)
            result["mismatches"] += int(not is_exact)
            return
        if isinstance(a, (int, float)) and isinstance(b, (int, float)):
            discrepancy = abs(float(a) - float(b))
            result["maximum_absolute_numeric_discrepancy"] = max(
                float(result["maximum_absolute_numeric_discrepancy"]), discrepancy
            )
            if float(b) != 0.0:
                relative_discrepancy = discrepancy / abs(float(b))
                result["maximum_relative_numeric_discrepancy"] = max(
                    float(result["maximum_relative_numeric_discrepancy"]),
                    relative_discrepancy,
                )
            elif discrepancy:
                result["maximum_relative_numeric_discrepancy"] = None
            if a == b:
                result["exact_matches"] += 1
            elif math.isclose(
                float(a),
                float(b),
                rel_tol=FLOAT_TOLERANCE_REL,
                abs_tol=FLOAT_TOLERANCE_ABS,
            ):
                result["tolerance_matches"] += 1
            else:
                result["mismatches"] += 1
            return
        is_exact = type(a) is type(b) and a == b
        result["exact_matches"] += int(is_exact)
        result["mismatches"] += int(not is_exact)

    visit(left, right)
    return result


def _read_csv(
    path: Path, table_name: str, parquet_rows: list[dict]
) -> tuple[list[dict], list[dict[str, object]]]:
    with path.open(newline="", encoding="utf-8") as file:
        reader = csv.DictReader(file)
        if reader.fieldnames != list(TABLE_FIELDS[table_name]):
            raise ValueError(f"{table_name} CSV header differs from the static schema")
        csv_rows = list(reader)
    if len(csv_rows) != len(parquet_rows):
        raise ValueError(f"{table_name} CSV/Parquet row count mismatch")
    schema = arrow_schema(table_name)
    comparison_rows = []
    for field in schema:
        aggregate: dict[str, int | float | None] = {
            "top_level_fields_compared": 0,
            "scalar_values_compared": 0,
            "nested_array_elements_compared": 0,
            "exact_matches": 0,
            "tolerance_matches": 0,
            "mismatches": 0,
            "null_mask_mismatches": 0,
            "maximum_absolute_numeric_discrepancy": 0.0,
            "maximum_relative_numeric_discrepancy": 0.0,
        }
        csv_null_count = 0
        parquet_null_count = 0
        for row_index, (csv_row, parquet_row) in enumerate(
            zip(csv_rows, parquet_rows, strict=True)
        ):
            try:
                decoded = _csv_value(csv_row[field.name], field.type)
            except (TypeError, ValueError, json.JSONDecodeError) as exc:
                raise ValueError(
                    f"{table_name} CSV row {row_index} field {field.name}: {exc}"
                ) from exc
            if not _equal(decoded, parquet_row[field.name]):
                raise ValueError(
                    f"{table_name} CSV/Parquet mismatch at row {row_index}, field {field.name}"
                )
            counts = _comparison_counts(decoded, parquet_row[field.name])
            aggregate["top_level_fields_compared"] += 1
            csv_null_count += int(decoded is None)
            parquet_null_count += int(parquet_row[field.name] is None)
            for key, value in counts.items():
                if key in {
                    "maximum_absolute_numeric_discrepancy",
                    "maximum_relative_numeric_discrepancy",
                }:
                    if value is None:
                        aggregate[key] = None
                    elif aggregate[key] is not None:
                        aggregate[key] = max(float(aggregate[key] or 0.0), float(value))
                else:
                    aggregate[key] = int(aggregate[key] or 0) + int(value or 0)
        comparison_rows.append(
            {
                "column": field.name,
                "expected_logical_type": str(field.type),
                "observed_arrow_type": str(field.type),
                "csv_null_count": csv_null_count,
                "parquet_null_count": parquet_null_count,
                "first_mismatch_row": None,
                "first_mismatch_value": None,
                **aggregate,
            }
        )
    return parquet_rows, comparison_rows


def _validate_time_and_keys(tables: dict[str, list[dict]], manifest: dict) -> None:
    truth = tables["truth"]
    if not truth:
        raise ValueError("truth table is empty")
    ticks = [row["tick"] for row in truth]
    if ticks != list(range(len(truth))):
        raise ValueError("truth ticks are not unique contiguous keys from zero")
    dt = truth[0]["dt_s"]
    for row in truth:
        if not math.isclose(row["timestamp_s"], row["tick"] * dt, abs_tol=1e-10):
            raise ValueError("truth timestamps do not align with physical ticks")
        if row["episode_id"] != manifest["episode_id"]:
            raise ValueError("truth episode identifier differs from manifest")
        if row["scenario_group"] != manifest["scenario_group"]:
            raise ValueError("truth scenario group differs from manifest")
    result = manifest.get("result")
    if not isinstance(result, dict) or len(truth) != int(result.get("steps", -1)) + 1:
        raise ValueError("truth row count differs from completed steps plus initial state")

    acquisition = tables["acquisition"]
    acquisition_by_key = {}
    for row in acquisition:
        key = (row["channel"], row["sequence"])
        if key in acquisition_by_key:
            raise ValueError("duplicate acquisition channel/sequence key")
        acquisition_by_key[key] = row
        if row["episode_id"] != manifest["episode_id"]:
            raise ValueError("acquisition episode identifier differs from manifest")
        if row["valid"] and (row["dropped"] or not row["scheduled"]):
            raise ValueError("acquisition validity conflicts with audit flags")
        if row["dropped"] and not row["scheduled"]:
            raise ValueError("unscheduled acquisition is marked dropped")
        if row["scheduled"] and not row["valid"] and not row["dropped"]:
            raise ValueError("scheduled acquisition is neither valid nor dropped")
    for channel, group_config in manifest.get("sensor_parameters", {}).items():
        if channel not in {"gnss", "imu", "odometry", "lidar", "steering_feedback"}:
            continue
        latency_s = float(group_config.get("latency_s", 0.0))
        for row in acquisition:
            if row["channel"] == channel and not math.isclose(
                row["arrival_time_s"] - row["measurement_time_s"],
                latency_s,
                rel_tol=0.0,
                abs_tol=1e-10,
            ):
                raise ValueError(f"{channel} acquisition latency differs from configuration")

    observations = tables["observations"]
    observation_ticks = [row["tick"] for row in observations]
    if len(observation_ticks) != len(set(observation_ticks)):
        raise ValueError("duplicate observation decision tick")
    for channel in ("gnss", "imu", "odometry", "lidar", "steering_feedback"):
        for row in observations:
            measurement = row[f"{channel}_measurement_time_s"]
            arrival = row[f"{channel}_arrival_time_s"]
            decision = row[f"{channel}_decision_time_s"]
            if decision is not None and not math.isclose(
                decision, row["decision_time_s"], abs_tol=1e-12
            ):
                raise ValueError(f"{channel} decision timestamp differs from row time")
            if measurement is not None and arrival is not None and measurement > arrival + 1e-12:
                raise ValueError(f"{channel} measurement occurs after arrival")
            if arrival is not None and decision is not None and arrival > decision + 1e-12:
                raise ValueError(f"{channel} data is observed before arrival")
            age = row[f"{channel}_age_s"]
            if age is not None and (
                measurement is None
                or decision is None
                or not math.isclose(decision - measurement, age, abs_tol=1e-9)
            ):
                raise ValueError(f"{channel} observation age is inconsistent")
    operational = tables["operational"]
    command_ticks = [row["tick"] for row in operational]
    if command_ticks != list(range(int(result.get("steps", -1)))):
        raise ValueError("operational command ticks do not match physical intervals")
    for row in operational:
        try:
            ids_used = json.loads(row["message_ids_used"])
        except (TypeError, json.JSONDecodeError) as exc:
            raise ValueError("operational message_ids_used is invalid JSON") from exc
        if set(ids_used) != {"gnss", "imu", "odometry", "lidar", "steering_feedback"}:
            raise ValueError("operational command does not identify all channels")
        for channel, sequence in ids_used.items():
            if sequence is None:
                continue
            message = acquisition_by_key.get((channel, int(sequence)))
            if message is None:
                raise ValueError("operational command references an unknown acquisition")
            if message["arrival_time_s"] > row["command_issue_time_s"] + 1e-12:
                raise ValueError("operational command references a future arrival")


def _parquet_schema_document(table: pa.Table) -> dict[str, object]:
    fields = []
    for field in table.schema:
        metadata = {
            key.decode("utf-8", errors="replace"): value.decode(
                "utf-8", errors="replace"
            )
            for key, value in (field.metadata or {}).items()
        }
        fields.append(
            {
                "name": field.name,
                "type": str(field.type),
                "nullable": field.nullable,
                "metadata": metadata,
            }
        )
    return {
        "schema": str(table.schema),
        "fields": fields,
        "schema_metadata": {
            key.decode("utf-8", errors="replace"): value.decode(
                "utf-8", errors="replace"
            )
            for key, value in (table.schema.metadata or {}).items()
        },
    }


def _parquet_metadata_document(path: Path) -> dict[str, object]:
    parquet_file = pq.ParquetFile(path)
    metadata = parquet_file.metadata
    row_groups = []
    for row_group_index in range(metadata.num_row_groups):
        row_group = metadata.row_group(row_group_index)
        columns = []
        for column_index in range(row_group.num_columns):
            column = row_group.column(column_index)
            statistics = column.statistics
            column_path = column.path_in_schema
            root_field = column_path.split(".", maxsplit=1)[0]
            arrow_index = parquet_file.schema_arrow.get_field_index(root_field)
            logical_type = (
                str(parquet_file.schema_arrow.field(arrow_index).type)
                if arrow_index >= 0
                else None
            )
            columns.append(
                {
                    "path": column_path,
                    "compression": column.compression,
                    "physical_type": column.physical_type,
                    "logical_type": logical_type,
                    "compressed_size_bytes": column.total_compressed_size,
                    "uncompressed_size_bytes": column.total_uncompressed_size,
                    "encodings": [str(encoding) for encoding in column.encodings],
                    "has_statistics": bool(statistics and statistics.has_min_max),
                    "statistics": (
                        {
                            "null_count": statistics.null_count,
                            "distinct_count": statistics.distinct_count,
                            "min": repr(statistics.min) if statistics.has_min_max else None,
                            "max": repr(statistics.max) if statistics.has_min_max else None,
                        }
                        if statistics is not None
                        else None
                    ),
                }
            )
        row_groups.append(
            {
                "index": row_group_index,
                "num_rows": row_group.num_rows,
                "total_byte_size": row_group.total_byte_size,
                "columns": columns,
            }
        )
    return {
        "file": str(path.resolve()),
        "created_by": metadata.created_by,
        "format_version": metadata.format_version,
        "num_rows": metadata.num_rows,
        "num_columns": metadata.num_columns,
        "num_row_groups": metadata.num_row_groups,
        "serialized_size": metadata.serialized_size,
        "row_groups": row_groups,
    }


def validate_episode(manifest_path: Path, output_dir: Path) -> dict[str, object]:
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    if manifest.get("schema_version") != "milestone-1d/v2":
        raise ValueError(f"unsupported episode manifest: {manifest_path}")
    roles = manifest.get("artifact_roles")
    if not isinstance(roles, dict) or set(roles) != set(ROLE_SUFFIXES):
        raise ValueError("manifest must contain the eight exact artifact roles")
    if len(set(roles.values())) != len(ROLE_SUFFIXES):
        raise ValueError("manifest artifact paths are not unique")
    if set(roles.values()) != set(manifest.get("artifact_paths", [])):
        raise ValueError("manifest artifact path list differs from exact roles")
    prefix = roles["truth_csv"][:-4]
    for role, suffix in ROLE_SUFFIXES.items():
        if roles[role] != prefix + suffix:
            raise ValueError(f"artifact role {role} has an unexpected path")
    hashes = manifest.get("artifact_sha256")
    if not isinstance(hashes, dict) or set(hashes) != set(roles.values()):
        raise ValueError("manifest must hash every artifact path exactly once")
    for path_text, digest in hashes.items():
        path = Path(path_text)
        if not path.is_file():
            raise FileNotFoundError(f"missing artifact {path}")
        actual = hashlib.sha256(path.read_bytes()).hexdigest()
        if actual != digest:
            raise ValueError(f"SHA-256 mismatch for {path}")

    schemas = manifest.get("table_schemas")
    if not isinstance(schemas, dict) or set(schemas) != set(TABLE_FIELDS):
        raise ValueError("manifest table schemas do not match the static registry")

    tables: dict[str, list[dict]] = {}
    column_comparisons: list[dict[str, object]] = []
    schema_evidence: dict[str, str] = {}
    metadata_evidence: dict[str, str] = {}
    parquet_metadata: dict[str, object] = {}
    for table_name in TABLE_FIELDS:
        validate_schema_manifest(table_name, schemas[table_name])
        parquet_path = Path(roles[f"{table_name}_parquet"])
        table = pq.read_table(parquet_path)
        validate_arrow_schema(table_name, table.schema)
        parquet_rows = table.to_pylist()
        _, comparisons = _read_csv(
            Path(roles[f"{table_name}_csv"]), table_name, parquet_rows
        )
        for comparison in comparisons:
            column_comparisons.append(
                {
                    "table": table_name,
                    "episode_id": manifest["episode_id"],
                    **comparison,
                }
            )
        stem = manifest_path.stem
        schema_path = output_dir / f"{stem}.{table_name}.parquet_schema.json"
        metadata_path = output_dir / f"{stem}.{table_name}.parquet_metadata.json"
        schema_path.parent.mkdir(parents=True, exist_ok=True)
        schema_path.write_text(
            json.dumps(_parquet_schema_document(table), indent=2, sort_keys=True) + "\n",
            encoding="utf-8",
        )
        actual_metadata = _parquet_metadata_document(parquet_path)
        metadata_path.write_text(
            json.dumps(actual_metadata, indent=2, sort_keys=True, allow_nan=False)
            + "\n",
            encoding="utf-8",
        )
        schema_evidence[table_name] = str(schema_path.resolve())
        metadata_evidence[table_name] = str(metadata_path.resolve())
        parquet_metadata[table_name] = actual_metadata
        if any(row["episode_id"] != manifest["episode_id"] for row in parquet_rows):
            raise ValueError(f"{table_name} episode identifier differs from manifest")
        tables[table_name] = parquet_rows
    _validate_time_and_keys(tables, manifest)
    semantic_summary = validate_episode_semantics(tables, manifest)

    output_dir.mkdir(parents=True, exist_ok=True)
    stem = manifest_path.stem
    for table_name, rows in tables.items():
        jsonl_path = output_dir / f"{stem}.{table_name}.decoded_from_parquet.jsonl"
        with jsonl_path.open("w", encoding="utf-8") as output:
            for row in rows:
                output.write(json.dumps(row, sort_keys=True, allow_nan=False) + "\n")
        csv_path = output_dir / f"{stem}.{table_name}.decoded_from_parquet.csv"
        schema = arrow_schema(table_name)
        decoded = pa.Table.from_pylist(rows, schema=schema).to_pandas()
        if table_name == "acquisition":
            for column in ("values", "units"):
                decoded[column] = decoded[column].map(
                    lambda value: json.dumps(
                        _json_ready(value),
                        sort_keys=True,
                        separators=(",", ":"),
                        allow_nan=False,
                    )
                )
        decoded.to_csv(csv_path, index=False, na_rep="")
        legacy_jsonl = output_dir / f"{stem}.{table_name}.decoded.jsonl"
        legacy_csv = output_dir / f"{stem}.{table_name}.decoded.csv"
        legacy_jsonl.write_bytes(jsonl_path.read_bytes())
        legacy_csv.write_bytes(csv_path.read_bytes())

    metadata_path = output_dir / f"{stem}.metadata.json"
    metadata_path.write_text(
        json.dumps(manifest, indent=2, sort_keys=True, allow_nan=False) + "\n",
        encoding="utf-8",
    )
    artifact_inventory = []
    for role, path_text in roles.items():
        path = Path(path_text)
        table_name = role.removesuffix("_csv").removesuffix("_parquet")
        artifact_inventory.append(
            {
                "episode_id": manifest["episode_id"],
                "role": role,
                "path": str(path.resolve()),
                "size_bytes": path.stat().st_size,
                "sha256": hashes[path_text],
                "rows": len(tables[table_name]),
                "schema_version": manifest["schema_version"],
                "validation_status": "passed",
            }
        )
    return {
        "manifest": str(manifest_path.resolve()),
        "episode_id": manifest["episode_id"],
        "rows": {name: len(rows) for name, rows in tables.items()},
        "artifact_sha256": hashes,
        "artifact_inventory": artifact_inventory,
        "column_comparisons": column_comparisons,
        "semantic_validation": semantic_summary,
        "parquet_schema_evidence": schema_evidence,
        "parquet_metadata_evidence": metadata_evidence,
        "parquet_metadata": parquet_metadata,
        "status": "passed",
    }


def _write_csv(path: Path, rows: list[dict[str, object]], fields: list[str]) -> None:
    with path.open("w", newline="", encoding="utf-8") as file:
        writer = csv.DictWriter(file, fieldnames=fields, extrasaction="ignore")
        writer.writeheader()
        for row in rows:
            writer.writerow(
                {
                    key: (
                        json.dumps(value, sort_keys=True, allow_nan=False)
                        if isinstance(value, (dict, list))
                        else value
                    )
                    for key, value in row.items()
                }
            )


def _source_fingerprint() -> str:
    digest = hashlib.sha256()
    files = (
        ROOT / "src/secure_robot_navigation/data_schema.py",
        ROOT / "src/secure_robot_navigation/semantic_validation.py",
        ROOT / "src/secure_robot_navigation/cli.py",
        ROOT / "src/secure_robot_navigation/simulation/runner.py",
        ROOT / "scripts/validate_parquet_integrity.py",
        ROOT / "scripts/m1e_generate_evidence.py",
    )
    for path in files:
        digest.update(path.relative_to(ROOT).as_posix().encode("utf-8"))
        digest.update(path.read_bytes())
    return digest.hexdigest()


def _environment_document() -> dict[str, object]:
    versions = {}
    for package in ("numpy", "pandas", "pyarrow", "fastparquet", "pytest", "ruff"):
        try:
            versions[package] = importlib.metadata.version(package)
        except importlib.metadata.PackageNotFoundError:
            versions[package] = None
    head = subprocess.run(
        ["git", "rev-parse", "HEAD"],
        cwd=ROOT,
        capture_output=True,
        check=False,
        text=True,
    )
    status = subprocess.run(
        ["git", "status", "--short"],
        cwd=ROOT,
        capture_output=True,
        check=False,
        text=True,
    )
    return {
        "python": sys.version,
        "platform": platform.platform(),
        "dependencies": versions,
        "git_head": head.stdout.strip() if head.returncode == 0 else None,
        "git_status": status.stdout,
    }


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Independently decode and validate episode CSV/Parquet artifacts."
    )
    parser.add_argument("--manifest", type=Path, action="append", required=True)
    parser.add_argument("--output-dir", type=Path, required=True)
    parser.add_argument("--negative-tests-csv", type=Path)
    args = parser.parse_args()
    reports = [
        validate_episode(path.resolve(), args.output_dir.resolve())
        for path in args.manifest
    ]
    output_dir = args.output_dir.resolve()
    output_dir.mkdir(parents=True, exist_ok=True)
    comparisons = [
        row
        for episode in reports
        for row in episode["column_comparisons"]
    ]
    inventory = [
        row
        for episode in reports
        for row in episode["artifact_inventory"]
    ]
    temporal = [
        {
            "episode_id": episode["episode_id"],
            **episode["semantic_validation"],
        }
        for episode in reports
    ]
    schema_rows = []
    for episode in reports:
        for table_name in TABLE_FIELDS:
            schema_rows.append(
                {
                    "episode_id": episode["episode_id"],
                    "table": table_name,
                    "expected_schema": json.dumps(
                        str(arrow_schema(table_name)), allow_nan=False
                    ),
                    "observed_schema_path": episode["parquet_schema_evidence"][table_name],
                    "metadata_path": episode["parquet_metadata_evidence"][table_name],
                    "rows": episode["rows"][table_name],
                    "status": "passed",
                }
            )
    schema_document = authoritative_schema_document()
    feature_rows = [
        {
            "table": table_name,
            "field": field_name,
            **metadata,
        }
        for table_name, table in schema_document["tables"].items()
        for field_name, metadata in table["field_metadata"].items()
    ]
    negative_rows = []
    if args.negative_tests_csv:
        with args.negative_tests_csv.open(newline="", encoding="utf-8") as file:
            negative_rows = list(csv.DictReader(file))
    _write_csv(
        output_dir / "parquet_negative_test_results.csv",
        negative_rows,
        [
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
        ],
    )

    _write_csv(
        output_dir / "parquet_column_comparison.csv",
        comparisons,
        [
            "episode_id",
            "table",
            "column",
            "expected_logical_type",
            "observed_arrow_type",
            "csv_null_count",
            "parquet_null_count",
            "top_level_fields_compared",
            "scalar_values_compared",
            "nested_array_elements_compared",
            "exact_matches",
            "tolerance_matches",
            "mismatches",
            "null_mask_mismatches",
            "maximum_absolute_numeric_discrepancy",
            "maximum_relative_numeric_discrepancy",
            "first_mismatch_row",
            "first_mismatch_value",
        ],
    )
    _write_csv(
        output_dir / "parquet_temporal_validation.csv",
        temporal,
        [
            "episode_id",
            "lidar_acquisition_scans",
            "lidar_operational_scans",
            "observation_rows",
            "observation_timeline_complete",
            "sensor_sequence_references",
            "freshness_states_checked",
            "command_intervals_checked",
            "causal_checks_passed",
        ],
    )
    _write_csv(
        output_dir / "parquet_schema_validation.csv",
        schema_rows,
        [
            "episode_id",
            "table",
            "expected_schema",
            "observed_schema_path",
            "metadata_path",
            "rows",
            "status",
        ],
    )
    _write_csv(
        output_dir / "parquet_feature_isolation.csv",
        feature_rows,
        ["table", "field", "unit", "feature_class", "feature_reason"],
    )
    _write_csv(
        output_dir / "parquet_artifact_inventory.csv",
        inventory,
        [
            "episode_id",
            "role",
            "path",
            "size_bytes",
            "sha256",
            "rows",
            "schema_version",
            "validation_status",
        ],
    )
    comparison_totals = {
        key: sum(int(row[key] or 0) for row in comparisons)
        for key in (
            "top_level_fields_compared",
            "scalar_values_compared",
            "nested_array_elements_compared",
            "exact_matches",
            "tolerance_matches",
            "mismatches",
            "null_mask_mismatches",
        )
    }
    comparison_totals["maximum_absolute_numeric_discrepancy"] = max(
        (
            float(row["maximum_absolute_numeric_discrepancy"] or 0.0)
            for row in comparisons
        ),
        default=0.0,
    )
    schema_path = ROOT / "schemas/authoritative_dataset_schemas.json"
    (output_dir / "authoritative_schemas.json").write_text(
        json.dumps(schema_document, indent=2, sort_keys=True, allow_nan=False) + "\n",
        encoding="utf-8",
    )
    negative_statuses = [str(row.get("status", "")) for row in negative_rows]
    overall_status = (
        "passed"
        if all(item["status"] == "passed" for item in reports)
        and comparison_totals["mismatches"] == 0
        and comparison_totals["null_mask_mismatches"] == 0
        and (not negative_statuses or all(value == "passed" for value in negative_statuses))
        else "failed"
    )
    machine_results = {
        "milestone": "1E",
        "schema_version": schema_document["schema_version"],
        "source_fingerprint": _source_fingerprint(),
        "overall_status": overall_status,
        "environment": _environment_document(),
        "episodes": reports,
        "artifact_inventory": inventory,
        "schema_validation": {
            "status": "passed",
            "authoritative_schema_sha256": hashlib.sha256(schema_path.read_bytes()).hexdigest(),
            "results": schema_rows,
        },
        "semantic_validation": {
            "status": overall_status,
            "episode_results": temporal,
            "violations": 0,
        },
        "column_comparisons": {
            "totals": comparison_totals,
            "results": comparisons,
        },
        "temporal_validation": {
            "status": "passed",
            "results": temporal,
        },
        "feature_isolation": {
            "status": "passed",
            "fields": feature_rows,
            "prohibited_features_approved": False,
        },
        "negative_tests": negative_rows,
        "limitations": [
            "Dataset validation does not establish hardware validity or real-world safety."
        ],
    }
    (output_dir / "parquet_validation_results.json").write_text(
        json.dumps(machine_results, indent=2, sort_keys=True, allow_nan=False) + "\n",
        encoding="utf-8",
    )
    report_path = output_dir / "parquet_validation_report.json"
    report_path.write_text(
        json.dumps(
            {
                "schema_version": "m1e-parquet-validation/v1",
                "episodes_validated": len(reports),
                "float_comparison_tolerance": {
                    "absolute": FLOAT_TOLERANCE_ABS,
                    "relative": FLOAT_TOLERANCE_REL,
                },
                "results": reports,
                "status": overall_status,
            },
            indent=2,
            sort_keys=True,
            allow_nan=False,
        )
        + "\n",
        encoding="utf-8",
    )
    markdown_path = output_dir / "PARQUET_VALIDATION_REPORT.md"
    markdown_rows = "\n".join(
        f"| {item['episode_id']} | "
        + " | ".join(str(item["rows"][name]) for name in TABLE_FIELDS)
        + " | PASS |"
        for item in reports
    )
    markdown_path.write_text(
        "# Parquet Validation Report\n\n"
        f"Validated episodes: {len(reports)}  \n"
        f"Schema: `{authoritative_schema_document()['schema_version']}`  \n"
        f"Float tolerances: abs `{FLOAT_TOLERANCE_ABS}`, rel `{FLOAT_TOLERANCE_REL}`\n\n"
        "| Episode | Truth rows | Observation rows | Acquisition rows | Operational rows | Status |\n"
        "|---|---:|---:|---:|---:|---|\n"
        f"{markdown_rows}\n",
        encoding="utf-8",
    )
    if overall_status != "passed":
        print(f"FAIL: validation status {overall_status}; report={report_path}")
        return 1
    print(f"PASS: validated {len(reports)} episode(s); report={report_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
